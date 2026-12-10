import { describe, expect, test } from 'claude-code/testing'

import type { PileView, Transition } from '../../../types'
import { fillFor, levelFor } from '../../pile'

import { snowTopAt } from './geometry'
import { surfaceAt } from './snow'
import { renderWinter } from './scene'

const view = (percent: number | null, transition: Transition = 'none', fromPercent = percent ?? 0): PileView => ({
  level: levelFor(percent),
  fill: fillFor(percent),
  percent: percent === null ? null : Math.round(percent),
  from: levelFor(fromPercent),
  fromFill: fillFor(fromPercent),
  transition,
  time: 42,
  fullWindow: null,
})
const draw = (percent: number | null, transition: Transition = 'none', fromPercent?: number) =>
  renderWinter(view(percent, transition, fromPercent), 0)
const depth = (svg: string, cls: string) => Number(svg.match(new RegExp(`class="${cls}" data-depth="([\\d.]+)"`))?.[1])
const darkBlock = (svg: string) => svg.match(/@media \(prefers-color-scheme: dark\)\{(.*?)\}@media/)?.[1] ?? ''

const LEFT_STAGE = '<svg width="59.83%" height="100%" viewBox="0 0 700 1000" preserveAspectRatio="xMinYMax meet" overflow="visible">'
const RIGHT_STAGE = '<svg x="59.83%" width="40.17%" height="100%" viewBox="530 0 470 1000" preserveAspectRatio="xMaxYMax meet" overflow="visible">'
const SIGN_STAGE = '<svg width="59.83%" height="100%" viewBox="0 0 700 1000" preserveAspectRatio="xMinYMin meet" overflow="visible">'

describe('the snow', () => {
  test("its top sits at the level for its fill", () => {
    expect(draw(90)).toContain('data-top="525"')
    expect(draw(0)).toContain('data-top="913"')
  })

  test('with no reading the scene is the plain dusting', () => {
    const svg = draw(null)

    expect(svg).toContain('data-level="0"')
    expect(svg).toContain('data-top="913"')
  })
})

describe('the layout', () => {
  test('the big tree is on the left stage; the house and the snow share the right one', () => {
    const svg = draw(30)
    const left = svg.indexOf(LEFT_STAGE)
    const right = svg.indexOf(RIGHT_STAGE)

    expect(left).toBeGreaterThan(-1)
    expect(right).toBeGreaterThan(left)
    expect(svg.indexOf('class="tree"')).toBeGreaterThan(left)
    expect(svg.indexOf('class="tree"')).toBeLessThan(right)
    expect(svg.indexOf('class="house"')).toBeGreaterThan(right)
    expect(svg.indexOf('class="snow-band"')).toBeGreaterThan(svg.indexOf('class="house"'))
  })

  test('the sign hangs top-left, in front of everything', () => {
    const svg = draw(30)
    const after = svg.slice(svg.indexOf(SIGN_STAGE))

    expect(svg.indexOf(SIGN_STAGE)).toBeGreaterThan(svg.indexOf(RIGHT_STAGE))
    expect(after).toContain('class="sign"')
    expect(after.slice(SIGN_STAGE.length)).not.toContain('<svg')
  })
})

// The board's bottom edge, and the baseline of a line of text on it.
const boardBottom = (svg: string) => {
  const [, y = 'NaN', height = 'NaN'] = svg.match(/<rect class="board" x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"/) ?? []

  return Number(y) + Number(height)
}
const baseline = (svg: string, text: string) => Number(svg.match(new RegExp(`<text [^>]*y="([\\d.]+)"[^>]*>${text}</text>`))?.[1])

describe('the sign', () => {
  test('shows the exact percent', () => {
    expect(renderWinter({ ...view(42), percent: 42 }, 0)).toMatch(/<text class="numerals"[^>]*>42%<\/text>/)
  })

  test('shows a dash before there is any reading', () => {
    expect(draw(null)).toMatch(/<text class="numerals"[^>]*>—<\/text>/)
  })

  test('measuring to auto-compact: that percent big, the whole window small under the caption, all on the board', () => {
    const svg = renderWinter({ ...view(51), fullWindow: { percent: 20 } }, 0)
    expect(svg).toMatch(/<text class="numerals"[^>]*>51%<\/text>/)
    expect(svg).toMatch(/<text class="caption"[^>]*>TO COMPACT<\/text>/)
    expect(baseline(svg, '20% of window')).toBeGreaterThan(baseline(svg, 'TO COMPACT'))
    expect(baseline(svg, '20% of window')).toBeLessThan(boardBottom(svg) - 2)
  })

  test('measuring the whole window: CONTEXT and no small line', () => {
    const svg = draw(42)
    expect(svg).toMatch(/<text class="caption"[^>]*>CONTEXT<\/text>/)
    expect(svg).not.toContain('of window')
  })
})

describe('snow on things', () => {
  test('gathers on the roof, the tree and the sign as context fills', () => {
    const low = draw(30)
    const high = draw(60)

    for (const cls of ['roof-snow', 'cap', 'sign-snow']) {
      expect(depth(low, cls)).toBeLessThan(depth(high, cls))
    }
  })
})

describe('warnings', () => {
  test('from 75% the windows glow warmer and the numerals turn warm', () => {
    const svg = draw(75)

    expect(svg).toContain('data-fill="75" class="warm">')
    expect(draw(70)).not.toContain('class="warm"')
    expect(svg).toMatch(/\.warm \.glass\{fill:#[0-9a-f]{6}\}/)
    expect(svg).toMatch(/\.warm \.numerals\{fill:#[0-9a-f]{6}\}/)
  })
})

describe('modes and motion', () => {
  test('every themed part has a dark color', () => {
    const dark = darkBlock(draw(30))

    for (const cls of ['.ground', '.snow', '.glass', '.board', '.tree', '.roof', '.tier-shade']) {
      expect(dark).toContain(cls)
    }
  })

  test('nothing in the settled scene waits on an animation to be seen', () => {
    const svg = draw(60)

    for (const cls of ['snow', 'snow-band', 'house', 'tree', 'sign', 'roof-snow', 'cap']) {
      expect(svg).not.toContain(`.${cls}{opacity:0`)
    }
  })
})

describe('moves', () => {
  test('a step up raises the snow from the old level', () => {
    const svg = draw(35, 'grow', 30)

    expect(svg).toContain('class="snow-band rise"')
    expect(svg).toContain('@keyframes rise{from{transform:translateY(21.6px)}')
  })

  test('a jump of several steps rises the whole way in one go', () => {
    expect(draw(40, 'grow', 10)).toContain(`@keyframes rise{from{transform:translateY(${Math.round((snowTopAt(10) - snowTopAt(40)) * 10) / 10}px)}`)
  })

  test('a small drop eases the snow down with no other fuss', () => {
    const svg = draw(30, 'shrink', 35)

    expect(svg).toContain('class="snow-band sink"')
    expect(svg).not.toContain('class="slide')
    expect(svg).not.toContain('class="blow')
  })

  test("a compact slides the roof's snow off and blows the tree and the sign clear", () => {
    const svg = draw(10, 'scatter', 80)
    const tree = svg.slice(svg.indexOf('class="tree"'), svg.indexOf(RIGHT_STAGE))
    const sign = svg.slice(svg.indexOf(SIGN_STAGE))

    expect(svg).toContain('class="snow-band sink"')
    expect(svg).toContain('class="slide')
    expect(tree).toContain('class="blow')
    expect(sign).toContain('class="blow')
  })

  test("a settled scene doesn't move", () => {
    const svg = draw(30)

    for (const mark of [' rise"', ' sink"', 'class="slide', 'class="blow']) {
      expect(svg).not.toContain(mark)
    }
  })

  test('leaving snow is hidden when motion is off', () => {
    const svg = draw(10, 'scatter', 80)

    expect(svg).toContain('.slide{opacity:0')
    expect(svg).toContain('.blow{opacity:0')
  })
})

describe('moving snow', () => {
  test('the snow still reaches the bottom of the window while it sinks', () => {
    const svg = draw(0, 'scatter', 100)
    const shift = Number(svg.match(/@keyframes sink\{from\{transform:translateY\(-([\d.]+)px\)/)?.[1])
    const band = svg.match(/<g class="snow-band[^"]*"[^>]*><polygon class="snow" points="([^"]+)"/)?.[1] ?? ''
    const bottom = Math.max(...band.split(' ').map(point => Number(point.split(',')[1])))

    expect(shift).toBeGreaterThan(0)
    expect(bottom - shift).toBeGreaterThan(1000)
  })

  test('snow blowing or sliding off things is still snow-colored', () => {
    const svg = draw(10, 'scatter', 80)
    const snowRule = svg.match(/([^{}]*)\{fill:#fbfdff\}/)?.[1] ?? ''

    expect(snowRule.split(',')).toContain('.blow')
    expect(snowRule.split(',')).toContain('.slide')
    expect(snowRule.split(',')).toContain('.edge-snow')
  })
})

describe('the house at the top', () => {
  test('the chimney still stands clear of the snow at 100%', () => {
    const svg = draw(100)
    const [, x = 'NaN', y = 'NaN'] = svg.match(/<rect class="chimney" x="([\d.]+)" y="([\d.]+)"/) ?? []

    expect(surfaceAt(Number(x) + 16, 100) - Number(y)).toBeGreaterThan(15)
  })
})

// Every x,y pair in the points and rects inside a markup slice.
const xsOf = (markup: string) => [...markup.matchAll(/points="([^"]+)"/g)].flatMap(match => (match[1] ?? '').split(' ').map(point => Number(point.split(',')[0])))
const ysOf = (markup: string) => [...markup.matchAll(/points="([^"]+)"/g)].flatMap(match => (match[1] ?? '').split(' ').map(point => Number(point.split(',')[1])))

describe('placement', () => {
  test("the big tree sits well in from the window's left edge, clear of the app's sidebar", () => {
    const svg = draw(30)
    const tree = svg.slice(svg.indexOf('class="tree"'), svg.indexOf('</g>', svg.lastIndexOf('class="cap"')))

    expect(Math.min(...xsOf(tree))).toBeGreaterThan(200)
  })

  test('the sign hangs in by the same amount', () => {
    expect(draw(30)).toContain('<g transform="translate(280 0)"><g class="sign">')
  })

  test("the house and the tree stand on a strip of snow, above the window's bottom edge", () => {
    const svg = draw(0)
    const roof = svg.match(/<polygon class="roof" points="([^"]+)"/)?.[0] ?? ''

    expect(Math.max(...ysOf(roof))).toBeLessThan(950)
    expect(snowTopAt(0)).toBeLessThan(Math.max(...ysOf(roof)))
  })
})
