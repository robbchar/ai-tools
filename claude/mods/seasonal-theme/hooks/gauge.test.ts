import { describe, expect, test } from 'claude-code/testing'

import { gaugeFrom } from './gauge'

const context = (tokens: number | undefined, window = 1_000_000) =>
  tokens === undefined ? { window } : { window, tokens, percent: Math.round((tokens / window) * 100) }
const compact = (rawMaxTokens: number, isAutoCompactEnabled = true) => ({ rawMaxTokens, isAutoCompactEnabled })

describe('gaugeFrom', () => {
  test('a smaller auto-compact window: the percent of it used, and its share of the whole', () => {
    expect(gaugeFrom(context(204_000), compact(400_000))).toEqual({ live: 51, compactShare: 0.4 })
  })

  test('keeps the fraction, so the gauge steps on the exact figure', () => {
    expect(gaugeFrom(context(125_000), compact(400_000)).live).toBe(31.25)
  })

  test('no tokens yet, as in a fresh or just-compacted session: no reading, the share still known', () => {
    expect(gaugeFrom(context(undefined), compact(400_000))).toEqual({ live: null, compactShare: 0.4 })
  })

  test('a compaction window as big as the whole one measures the whole window', () => {
    expect(gaugeFrom(context(204_000), compact(1_000_000))).toEqual({ live: 20, compactShare: null })
  })

  test('auto-compact off measures the whole window', () => {
    expect(gaugeFrom(context(204_000), compact(400_000, false))).toEqual({ live: 20, compactShare: null })
  })

  test('no breakdown measures the whole window', () => {
    expect(gaugeFrom(context(204_000), undefined)).toEqual({ live: 20, compactShare: null })
    expect(gaugeFrom(context(undefined), undefined)).toEqual({ live: null, compactShare: null })
  })

  test('an empty compaction window measures the whole window', () => {
    expect(gaugeFrom(context(204_000), compact(0))).toEqual({ live: 20, compactShare: null })
  })
})
