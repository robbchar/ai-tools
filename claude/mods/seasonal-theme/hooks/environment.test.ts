import { describe, expect, test } from 'claude-code/testing'

import { badgeFor, statusLine } from './environment'

describe('badgeFor', () => {
  test('WSL and native Windows get different words', () => {
    expect(badgeFor('wsl')).toBe('WSL')
    expect(badgeFor('windows')).toBe('WIN')
  })

  test('other systems get their own', () => {
    expect(badgeFor('macos')).toBe('MAC')
    expect(badgeFor('linux')).toBe('LINUX')
  })

  test('an unknown system shows no badge', () => {
    expect(badgeFor('unknown')).toBeUndefined()
    expect(badgeFor(undefined)).toBeUndefined()
  })
})

describe('statusLine', () => {
  test('the badge alone before any reading', () => {
    expect(statusLine('WSL', { live: null, preview: null, compactShare: null })).toBe('WSL')
  })

  test('the badge and the live percent, rounded', () => {
    expect(statusLine('WSL', { live: 41.6, preview: null, compactShare: null })).toBe('WSL · 42% context')
  })

  test('a preview says so', () => {
    expect(statusLine('WIN', { live: 30, preview: 95, compactShare: null })).toBe('WIN · 95% context (preview)')
  })

  test('with no badge the percent still shows', () => {
    expect(statusLine(undefined, { live: 12, preview: null, compactShare: null })).toBe('12% context')
  })

  test('measuring to auto-compact: that percent first, then the whole window', () => {
    expect(statusLine('WSL', { live: 51.4, preview: null, compactShare: 0.4 })).toBe('WSL · 51% to compact · 21% context')
  })

  test('a preview to auto-compact says so once, at the end', () => {
    expect(statusLine('WSL', { live: 51, preview: 80, compactShare: 0.4 })).toBe('WSL · 80% to compact · 32% context (preview)')
  })

  test('measuring to auto-compact with no reading yet, the badge alone', () => {
    expect(statusLine('WSL', { live: null, preview: null, compactShare: 0.4 })).toBe('WSL')
  })

  test('with neither, the line clears', () => {
    expect(statusLine(undefined, { live: null, preview: null, compactShare: null })).toBeUndefined()
  })
})
