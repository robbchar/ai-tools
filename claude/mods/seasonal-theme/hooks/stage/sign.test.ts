import { describe, expect, test } from 'claude-code/testing'

import { signWords } from './sign'

describe('signWords', () => {
  test('measuring the whole window: its percent and CONTEXT, nothing under it', () => {
    expect(signWords({ percent: 42, fullWindow: null })).toEqual({ numerals: '42%', caption: 'CONTEXT', small: null })
  })

  test('measuring to auto-compact: that percent big, the whole window small', () => {
    expect(signWords({ percent: 51, fullWindow: { percent: 20 } })).toEqual({
      numerals: '51%',
      caption: 'TO COMPACT',
      small: '20% of window',
    })
  })

  test('dashes before any reading, in either', () => {
    expect(signWords({ percent: null, fullWindow: null }).numerals).toBe('—')
    expect(signWords({ percent: null, fullWindow: { percent: null } })).toEqual({
      numerals: '—',
      caption: 'TO COMPACT',
      small: '— of window',
    })
  })
})
