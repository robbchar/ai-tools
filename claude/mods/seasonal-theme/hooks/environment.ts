import type { SessionInfo } from 'claude-code'

import type { Reading } from '../types'

import { wholeOf } from './gauge'
import { effectivePercent } from './pile'

// Words, not colors, so the badge reads at a glance on any palette.
const BADGES: Partial<Record<NonNullable<SessionInfo['platform']>, string>> = {
  wsl: 'WSL',
  windows: 'WIN',
  macos: 'MAC',
  linux: 'LINUX',
}

export const badgeFor = (platform: SessionInfo['platform']): string | undefined =>
  platform === undefined ? undefined : BADGES[platform]

const gaugeWords = (reading: Reading, percent: number) => {
  const whole = wholeOf(reading, percent)

  return whole === null
    ? `${Math.round(percent)}% context`
    : `${Math.round(percent)}% to compact · ${Math.round(whole)}% context`
}

// The status line: the badge, then the gauge's percent (and the whole window's) once there is one.
export const statusLine = (badge: string | undefined, reading: Reading): string | undefined => {
  const percent = effectivePercent(reading)
  const context = percent === null ? undefined : `${gaugeWords(reading, percent)}${reading.preview === null ? '' : ' (preview)'}`
  const parts = [badge, context].filter((part): part is string => part !== undefined)

  return parts.length === 0 ? undefined : parts.join(' · ')
}
