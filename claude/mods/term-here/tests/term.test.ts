import { describe, expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'
import type { SessionInfo } from 'claude-code'

type On = Parameters<TestBody>[1]
type Platform = NonNullable<SessionInfo['platform']>

const run = (command: string) => ({
  command, args: '', origin: { kind: 'composer' as const },
  presentation: { isFullscreen: false, columns: 120 },
})

const DIR = 'C:\\Users\\robb\\code\\proj\\packages\\api'
const POSIX_DIR = '/home/robb/code/my proj'
const WT_FROM_WSL = '/mnt/c/Users/Admin/AppData/Local/Microsoft/WindowsApps/wt.exe'

const ok = { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
const fail = { value: { ...ok.value, exitCode: 1 } }
const missing = { value: { ...ok.value, exitCode: 127 } }

// Shell-wrapped launches (PowerShell scripts, detached Linux terminals) name their program at argv[4].
const label = (argv: readonly string[]) =>
  argv[0] === 'sh' ? (argv[4] ?? '')
    : argv[0] !== 'powershell.exe' ? (argv[0] ?? '')
    : argv[4]?.includes('Git Bash') ? 'wt-git-bash'
    : argv[4]?.includes('git-bash') ? 'git-bash'
    : 'powershell'

const onMachine = (on: On, platform: Platform | undefined, cwd: string) => {
  on('session.info', () => ({ value: { transcriptPath: '', platform } }))
  on('session.cwd', () => ({ value: cwd }))
}

describe('term-here on Windows', () => {
  test('/term opens Windows Terminal with the Git Bash profile first', async ($, on) => {
    const launched: string[] = []
    const envs: Array<Record<string, string> | undefined> = []
    onMachine(on, 'windows', DIR)
    on('process.run', (_$, e) => {
      launched.push(label(e.argv))
      envs.push(e.init?.env)
      return ok
    })

    const out = await $.command.run(run('term'))

    expect(launched).toEqual(['wt-git-bash'])
    expect(envs[0]).toEqual({ TERM_HERE_DIR: DIR })
    expect(out.text).toBe(`Opened Windows Terminal (Git Bash) at ${DIR}`)
  })

  test('mintty Git Bash gets the path through the env', async ($, on) => {
    const envs: Array<Record<string, string> | undefined> = []
    onMachine(on, 'windows', DIR)
    on('process.run', (_$, e) => {
      envs.push(e.init?.env)
      return label(e.argv) === 'git-bash' ? ok : fail
    })

    const out = await $.command.run(run('term'))

    expect(envs[1]).toEqual({ TERM_HERE_DIR: DIR })
    expect(out.text).toContain(`Opened Git Bash at ${DIR} (skipped Windows Terminal (Git Bash): exit 1`)
  })

  test('/term falls back wt+bash -> bash -> powershell -> wt', async ($, on) => {
    const launched: string[] = []
    onMachine(on, 'windows', DIR)
    on('process.run', (_$, e) => {
      const which = label(e.argv)
      launched.push(which)
      return which === 'wt.exe' ? ok : fail
    })

    const out = await $.command.run(run('term'))

    expect(launched).toEqual(['wt-git-bash', 'git-bash', 'powershell', 'wt.exe'])
    expect(out.text).toContain(`Opened Windows Terminal at ${DIR} (skipped`)
  })

  test('/term keeps going when a program cannot start, and says so when none does', async ($, on) => {
    const launched: string[] = []
    onMachine(on, 'windows', DIR)
    on('process.run', (_$, e) => {
      launched.push(label(e.argv))
      return { deny: 'ENOENT' }
    })

    const out = await $.command.run(run('term'))

    expect(launched).toEqual(['wt-git-bash', 'git-bash', 'powershell', 'wt.exe'])
    expect(out.text).toContain(`Couldn't start a terminal at ${DIR}`)
  })
})

describe('term-here under WSL', () => {
  test('opens the Ubuntu profile through its full wt.exe path, spaces intact', async ($, on) => {
    const argvs: Array<readonly string[]> = []
    onMachine(on, 'wsl', POSIX_DIR)
    on('process.run', (_$, e) => {
      argvs.push(e.argv)
      return ok
    })

    const out = await $.command.run(run('term'))

    expect(argvs).toEqual([
      [WT_FROM_WSL, 'new-tab', '-p', 'Ubuntu', 'wsl.exe', '--cd', POSIX_DIR],
    ])
    expect(out.text).toBe(`Opened Windows Terminal (WSL) at ${POSIX_DIR}`)
  })

  test('falls through to the Windows launchers when wt.exe is not there', async ($, on) => {
    const launched: string[] = []
    onMachine(on, 'wsl', POSIX_DIR)
    on('process.run', (_$, e) => {
      launched.push(label(e.argv))
      return e.argv[0] === 'wt.exe' ? ok : { deny: 'ENOENT' }
    })

    const out = await $.command.run(run('term'))

    expect(launched).toEqual([WT_FROM_WSL, 'wt-git-bash', 'git-bash', 'powershell', 'wt.exe'])
    expect(out.text).toContain(`Opened Windows Terminal at ${POSIX_DIR}`)
  })
})

describe('term-here on Linux', () => {
  test("opens Omarchy's default terminal, detached, the path one argument", async ($, on) => {
    const argvs: Array<readonly string[]> = []
    onMachine(on, 'linux', POSIX_DIR)
    on('process.run', (_$, e) => {
      argvs.push(e.argv)
      return ok
    })

    const out = await $.command.run(run('term'))

    expect(argvs).toHaveLength(1)
    const [argv] = argvs
    expect(argv?.slice(0, 2)).toEqual(['sh', '-c'])
    expect(argv?.[2]).toContain('setsid -f "$@"')
    expect(argv?.slice(4)).toEqual(['omarchy-launch-terminal', `--dir=${POSIX_DIR}`])
    expect(out.text).toBe(`Opened Omarchy terminal at ${POSIX_DIR}`)
  })

  test('falls back to xdg-terminal-exec off Omarchy', async ($, on) => {
    const argvs: Array<readonly string[]> = []
    onMachine(on, 'linux', POSIX_DIR)
    on('process.run', (_$, e) => {
      argvs.push(e.argv)
      return label(e.argv) === 'omarchy-launch-terminal' ? missing : ok
    })

    const out = await $.command.run(run('term'))

    expect(argvs.map(label)).toEqual(['omarchy-launch-terminal', 'xdg-terminal-exec'])
    expect(argvs[1]?.slice(4)).toEqual(['xdg-terminal-exec', `--dir=${POSIX_DIR}`])
    expect(out.text).toContain(`Opened default terminal (xdg-terminal-exec) at ${POSIX_DIR} (skipped Omarchy terminal: exit 127`)
  })

  test('tries no Windows or macOS program', async ($, on) => {
    const launched: string[] = []
    onMachine(on, 'linux', POSIX_DIR)
    on('process.run', (_$, e) => {
      launched.push(label(e.argv))
      return missing
    })

    const out = await $.command.run(run('term'))

    expect(launched).toEqual(['omarchy-launch-terminal', 'xdg-terminal-exec'])
    expect(out.text).toContain(`Couldn't start a terminal at ${POSIX_DIR}`)
  })
})

describe('term-here elsewhere', () => {
  test('macOS opens Terminal.app', async ($, on) => {
    const argvs: Array<readonly string[]> = []
    onMachine(on, 'macos', POSIX_DIR)
    on('process.run', (_$, e) => {
      argvs.push(e.argv)
      return ok
    })

    const out = await $.command.run(run('term'))

    expect(argvs).toEqual([['open', '-a', 'Terminal', POSIX_DIR]])
    expect(out.text).toBe(`Opened Terminal at ${POSIX_DIR}`)
  })

  test('an unknown platform tries every launcher', async ($, on) => {
    const launched: string[] = []
    onMachine(on, undefined, POSIX_DIR)
    on('process.run', (_$, e) => {
      launched.push(label(e.argv))
      return { deny: 'ENOENT' }
    })

    await $.command.run(run('term'))

    expect(launched).toEqual([
      'wt-git-bash', 'git-bash', 'powershell', 'wt.exe',
      'omarchy-launch-terminal', 'xdg-terminal-exec',
      'open',
    ])
  })
})
