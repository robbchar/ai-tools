import { describe, expect, test } from 'claude-code/testing'

import type { PileView, Transition } from '../../../types'
import { fillFor, levelFor } from '../../pile'

import { edgeSnowSteps, treeMarkup } from './tree'

const view = (percent: number, transition: Transition, fromPercent: number): PileView => ({
  level: levelFor(percent),
  fill: fillFor(percent),
  percent,
  from: levelFor(fromPercent),
  fromFill: fillFor(fromPercent),
  transition,
  time: 0,
  fullWindow: null,
})
const draw = (percent: number, transition: Transition = 'none', fromPercent = percent) =>
  treeMarkup(view(percent, transition, fromPercent), { css: [], dark: [] })

type Pt = { x: number; y: number }
const pointsOf = (tag: string): Pt[] =>
  (tag.match(/points="([^"]+)"/)?.[1] ?? '').split(' ').map(pair => {
    const [x = NaN, y = NaN] = pair.split(',').map(Number)

    return { x, y }
  })
const tagsOf = (markup: string, cls: string) => markup.match(new RegExp(`<polygon class="${cls}"[^>]*>`, 'g')) ?? []
const snowTags = (markup: string) => tagsOf(markup, 'edge-snow')
// Each tier's shape and the edge snow drawn with it, in drawing order.
const tiersOf = (svg: string) =>
  (svg.split('<g class="blow"')[0] ?? '')
    .split('<polygon class="tier"')
    .slice(1)
    .map(chunk => ({
      chunk,
      shape: pointsOf(chunk.slice(0, chunk.indexOf('/>'))),
      full: snowTags(chunk).filter(tag => !tag.includes('fill-opacity')).map(pointsOf),
      faint: snowTags(chunk).filter(tag => tag.includes('fill-opacity')).map(pointsOf),
      shade: tagsOf(chunk, 'tier-shade').map(tag => ({
        points: pointsOf(tag),
        opacity: Number(tag.match(/fill-opacity="([\d.]+)"/)?.[1] ?? 1),
      })),
    }))
const highest = (points: Pt[]) => points.reduce((top, p) => (p.y < top.y ? p : top))
// A tier's bottom edge at x, read off its drawn shape (apex first, then tip to tip).
const skirtAt = (shape: Pt[], x: number) => {
  const base = shape.slice(1)
  const k = Math.max(1, base.findIndex(p => p.x >= x))
  const [a = { x: NaN, y: NaN }, b = { x: NaN, y: NaN }] = [base[k - 1], base[k]]

  return a.y + ((b.y - a.y) * (x - a.x)) / (b.x - a.x)
}
const NOWHERE = { x: NaN, y: NaN }
// A tier's outermost points, one each side.
const tipsOf = (shape: Pt[]) => [
  shape.reduce((min, p) => (p.x < min.x ? p : min), shape[0] ?? NOWHERE),
  shape.reduce((max, p) => (p.x > max.x ? p : max), shape[0] ?? NOWHERE),
]
// Whether a point falls inside a closed outline.
const covers = (outline: Pt[], p: Pt) =>
  outline.reduce((inside, a, k) => {
    const b = outline.at(k - 1) ?? NOWHERE
    const crosses = a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x

    return crosses ? !inside : inside
  }, false)
// How sharply a closed outline turns at each point, in degrees.
const turnsOf = (shape: Pt[]) =>
  shape.map((p, k) => {
    const prev = shape.at(k - 1) ?? NOWHERE
    const next = shape[(k + 1) % shape.length] ?? NOWHERE
    const turn = Math.abs(Math.atan2(next.y - p.y, next.x - p.x) - Math.atan2(p.y - prev.y, p.x - prev.x)) * (180 / Math.PI)

    return turn > 180 ? 360 - turn : turn
  })

describe('the big tree', () => {
  test('is drawn from the bottom tier up, so each tier hangs over the one below', () => {
    const apexes = tiersOf(draw(30)).map(({ shape }) => shape[0]?.y ?? NaN)

    expect(apexes).toHaveLength(6)
    apexes.slice(1).forEach((y, k) => expect(y).toBeLessThan(apexes[k] ?? NaN))
  })

  test("each tier's skirt arches: its middle sits higher than its tips", () => {
    for (const { shape } of tiersOf(draw(30))) {
      const center = shape[0]?.x ?? NaN
      const base = shape.slice(1)
      const lowest = (side: Pt[]) => base.indexOf(side.reduce((low, p) => (p.y > low.y ? p : low)))
      const [fromLeft, toRight] = [lowest(base.filter(p => p.x < center)), lowest(base.filter(p => p.x > center))]
      const skirt = base.slice(fromLeft, toRight + 1)

      expect(skirtAt(shape, center)).toBeLessThan(Math.max(...base.map(p => p.y)) - 3)
      skirt.slice(1).forEach((p, k) => {
        const prev = skirt[k] ?? NOWHERE
        expect(p.y > prev.y).toBe(p.x > center && prev.x >= center)
      })
    }
  })

  test("every tier's outer tips are rounded, like a soft corner; only the peak stays sharp", () => {
    for (const { shape } of tiersOf(draw(30))) {
      const turns = turnsOf(shape)

      expect(turns[0]).toBeGreaterThan(60)
      expect(Math.max(...turns.slice(1))).toBeLessThan(45)
    }
  })

  test('only the top tier wears a cap', () => {
    const svg = draw(30)

    expect(svg.match(/class="cap"/g)).toHaveLength(1)
    expect(tiersOf(svg).at(-1)?.chunk).toContain('class="cap"')
  })

  test('full-white snow lies along both edges of every tier and covers its tips', () => {
    for (const percent of [0, 30, 60, 100]) {
      for (const { shape, full } of tiersOf(draw(percent))) {
        for (const tip of tipsOf(shape)) {
          expect(full.some(strip => covers(strip, tip))).toBe(true)
        }
      }
    }
  })

  test('under the tier above, edge snow is faint; it turns full white where that skirt ends', () => {
    const tiers = tiersOf(draw(60))

    tiers.slice(0, -1).forEach(({ shape, full, faint }, k) => {
      const center = shape[0]?.x ?? NaN
      const skirtEnd = (tipsOf(tiers[k + 1]?.shape ?? [])[1]?.x ?? NaN) - center

      expect(full).toHaveLength(2)
      expect(faint.length).toBeGreaterThan(0)
      for (const strip of full) {
        expect(Math.abs(highest(strip).x - center)).toBeGreaterThanOrEqual(skirtEnd - 3)
      }
      for (const strip of faint) {
        expect(Math.abs(highest(strip).x - center)).toBeLessThan(skirtEnd)
      }
    })
  })

  test('the top tier has nothing above it, so its edge snow is full white', () => {
    const top = tiersOf(draw(60)).at(-1)

    expect(top?.faint).toEqual([])
    expect(top?.full).toHaveLength(2)
  })

  test("a soft shadow falls just under each tier's skirt, on the tier below and nowhere else", () => {
    const tiers = tiersOf(draw(60))

    tiers.slice(0, -1).forEach(({ chunk, shape, shade }, k) => {
      const above = tiers[k + 1]?.shape ?? []
      // The peak and a point partway down its left edge, before the tip rounds off.
      const [apex = NOWHERE, edge = NOWHERE] = shape
      const bottom = Math.max(...shape.map(p => p.y))

      expect(shade.length).toBeGreaterThan(0)
      expect(chunk.indexOf('tier-shade')).toBeGreaterThan(chunk.lastIndexOf('edge-snow'))
      for (const band of shade) {
        const belowSkirt = band.points.map(p => p.y - skirtAt(above, p.x))

        expect(Math.min(...belowSkirt)).toBeGreaterThan(-0.5)
        expect(Math.min(...belowSkirt)).toBeLessThan(0.5)
        expect(band.opacity).toBeLessThan(1)
        for (const p of band.points) {
          const reach = ((p.y - apex.y) / (edge.y - apex.y)) * (apex.x - edge.x)

          expect(Math.abs(p.x - apex.x)).toBeLessThanOrEqual(reach + 0.3)
          expect(p.y).toBeLessThanOrEqual(bottom)
        }
      }
    })
    expect(tiers.at(-1)?.shade).toEqual([])
  })

  test('the edges gather more snow as context fills', () => {
    const lowest = (svg: string) => Math.max(...(tiersOf(svg)[0]?.full.flat().map(p => p.y) ?? []))

    expect(lowest(draw(60))).toBeGreaterThan(lowest(draw(30)))
  })

  test('a compact blows the snow off every tier, over the top of the whole tree', () => {
    const svg = draw(10, 'scatter', 80)

    expect(svg.split('<g class="blow"')).toHaveLength(7)
    expect(svg.indexOf('<g class="blow"')).toBeGreaterThan(svg.lastIndexOf('class="tier"'))
    expect(draw(80, 'grow', 75)).not.toContain('class="blow"')
  })
})

describe('edgeSnowSteps', () => {
  test('the top tier is open sky: one full-white layer from its apex', () => {
    expect(edgeSnowSteps(0)).toEqual([{ from: 0, alpha: 1 }])
  })

  test('a lower tier fades in over four steps, from under the arched skirt above to where that skirt ends', () => {
    const steps = edgeSnowSteps(1)
    const round = (n: number, places: number) => Math.round(n * 10 ** places) / 10 ** places
    let clear = 1
    const whiteness = steps.map(({ alpha }) => 1 - (clear *= 1 - alpha))

    expect(steps.map(({ from }) => round(from, 4))).toEqual([0.4802, 0.5338, 0.5874, 0.641])
    expect(whiteness.map(white => round(white, 5))).toEqual([0.25, 0.5, 0.75, 1])
  })
})
