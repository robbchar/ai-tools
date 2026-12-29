import { describe, expect, test } from 'claude-code/testing'

import type { PileView, Reading } from '../types'

import { fillFor, levelFor, settle } from './pile'

// A settled view at a percent, as the mod would hold it.
const at = (percent: number | null): PileView => {
  const level = levelFor(percent)
  const fill = fillFor(percent)

  return { level, fill, percent: percent === null ? null : Math.round(percent), from: level, fromFill: fill, transition: 'none', time: 1, fullWindow: null }
}
const live = (percent: number | null): Reading => ({ live: percent, preview: null, compactShare: null })

describe('levelFor', () => {
  test('each band starts at its lower bound', () => {
    expect(levelFor(0)).toBe(0)
    expect(levelFor(24.9)).toBe(0)
    expect(levelFor(25)).toBe(1)
    expect(levelFor(49.9)).toBe(1)
    expect(levelFor(50)).toBe(2)
    expect(levelFor(74.9)).toBe(2)
    expect(levelFor(75)).toBe(3)
    expect(levelFor(89.9)).toBe(3)
    expect(levelFor(90)).toBe(4)
    expect(levelFor(100)).toBe(4)
  })

  test('no reading draws the plain scene', () => {
    expect(levelFor(null)).toBe(0)
  })
})

describe('fillFor', () => {
  test('rounds down to a 5% step', () => {
    expect(fillFor(0)).toBe(0)
    expect(fillFor(4.9)).toBe(0)
    expect(fillFor(5)).toBe(5)
    expect(fillFor(37.2)).toBe(35)
    expect(fillFor(99.9)).toBe(95)
    expect(fillFor(100)).toBe(100)
  })

  test('no reading is empty', () => {
    expect(fillFor(null)).toBe(0)
  })
})

describe('settle', () => {
  test('the same whole percent asks for no redraw', () => {
    expect(settle(at(31.2), live(31.2), live(31.4), 7)).toBeNull()
  })

  test('a new percent within a step redraws for the sign, with no move', () => {
    expect(settle(at(31), live(31), live(34), 7)).toEqual({
      level: 1, fill: 30, percent: 34, from: 1, fromFill: 30, transition: 'none', time: 7, fullWindow: null,
    })
  })

  test('each 5% step grows the pile, within a level too', () => {
    expect(settle(at(31), live(31), live(36), 7)).toEqual({
      level: 1, fill: 35, percent: 36, from: 1, fromFill: 30, transition: 'grow', time: 7, fullWindow: null,
    })
  })

  test('jumping several steps grows from where it was', () => {
    expect(settle(at(null), live(null), live(80), 7)).toEqual({
      level: 3, fill: 80, percent: 80, from: 0, fromFill: 0, transition: 'grow', time: 7, fullWindow: null,
    })
  })

  test('reaching the wrap-up level dives', () => {
    expect(settle(at(85), live(85), live(92), 7)?.transition).toBe('dive')
    expect(settle(at(30), live(30), live(95), 7)?.transition).toBe('dive')
  })

  test('growing within the wrap-up level just grows', () => {
    expect(settle(at(91), live(91), live(96), 7)?.transition).toBe('grow')
  })

  test('a big drop, as after a compact, scatters', () => {
    expect(settle(at(93), live(93), live(12), 7)).toEqual({
      level: 0, fill: 10, percent: 12, from: 4, fromFill: 90, transition: 'scatter', time: 7, fullWindow: null,
    })
  })

  test('the reading going missing, as right after a compact, scatters', () => {
    expect(settle(at(60), live(60), live(null), 7)?.transition).toBe('scatter')
  })

  test('slipping just under a step edge shrinks instead of scattering', () => {
    expect(settle(at(50.4), live(50.4), live(49.6), 7)?.transition).toBe('shrink')
  })

  test('a preview stands in for the live reading, and clearing it returns to live', () => {
    const previewed = settle(at(30), live(30), { live: 30, preview: 95, compactShare: null }, 7)
    expect(previewed?.fill).toBe(95)

    const back = settle(at(95), { live: 30, preview: 95, compactShare: null }, live(30), 8)
    expect(back).toEqual({ level: 1, fill: 30, percent: 30, from: 4, fromFill: 95, transition: 'scatter', time: 8, fullWindow: null })
  })
})

describe('settle, measuring to auto-compact', () => {
  const toCompact = (percent: number | null, preview: number | null = null): Reading => ({ live: percent, preview, compactShare: 0.4 })
  const atCompact = (percent: number): PileView => ({ ...at(percent), fullWindow: { percent: Math.round(percent * 0.4) } })

  test('the gauge follows the percent to auto-compact; the whole window rides along for the sign', () => {
    expect(settle(at(10), live(10), toCompact(81), 7)).toEqual({
      level: 3, fill: 80, percent: 81, from: 0, fromFill: 10, transition: 'grow', time: 7, fullWindow: { percent: 32 },
    })
  })

  test("the whole window's percent is rounded from the exact figure, not the rounded one", () => {
    expect(settle(at(10), live(10), toCompact(51.4), 7)?.fullWindow).toEqual({ percent: 21 })
  })

  test('a preview stands in for both numbers', () => {
    expect(settle(atCompact(30), toCompact(30), toCompact(30, 80), 7)).toMatchObject({ percent: 80, fullWindow: { percent: 32 } })
  })

  test('before any reading the view already says it measures to auto-compact', () => {
    expect(settle(at(null), live(null), toCompact(null), 7)).toEqual({ ...at(null), time: 7, fullWindow: { percent: null } })
  })

  test('the same whole numbers ask for no redraw', () => {
    expect(settle(atCompact(51), toCompact(51), toCompact(51.2), 7)).toBeNull()
  })

  test("a change in the whole window's number alone redraws the sign, with no move", () => {
    const next = settle(atCompact(51), toCompact(51), { live: 51, preview: null, compactShare: 0.5 }, 7)
    expect(next).toMatchObject({ percent: 51, fullWindow: { percent: 26 }, transition: 'none' })
  })

  test('auto-compact turning off goes back to the plain look', () => {
    expect(settle(atCompact(51), toCompact(51), live(20), 7)).toMatchObject({ percent: 20, fullWindow: null })
  })
})
