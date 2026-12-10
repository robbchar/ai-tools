import type { PileView } from '../../../types'
import { r } from '../../stage/svg'
import type { Parts } from '../../stage/svg'

import { capFractionAt, edgeSnowAt, GROUND_Y, TREE } from './geometry'
import { blowCss, pts } from './shapes'

type Pt = readonly [number, number]
type Side = -1 | 1
type Tier = { readonly apex: number; readonly bottom: number; readonly half: number }
// Along a tier's edge (0 its apex, 1 its tip): where it comes out from under the tier
// above, and where that tier's skirt stops sheltering it.
type Shelter = { readonly start: number; readonly open: number }

const FADE_STEPS = 4
const DRIPS = 7
// How far each band of a skirt's shadow reaches down the tier below; stacked, darkest at the skirt.
const SHADE_BANDS = [18, 7] as const
// How far a skirt arches up at the trunk, as a share of its tier's half-width.
const ARCH = 0.08
const ARCH_STEPS = 8
const ROUND_STEPS = 6

const tierAt = (i: number): Tier => {
  const apex = GROUND_Y - TREE.height + i * TREE.height * 0.14

  return { apex, bottom: apex + TREE.height * 0.25, half: TREE.height * (0.075 + i * 0.042) }
}

// A tier's skirt height dx from the trunk: highest in the middle, lowest at the tips.
const skirtAt = (tier: Tier, dx: number) => tier.bottom - tier.half * ARCH * (1 - (dx / tier.half) ** 2)

// Points along a tier's skirt from one dx to another, lowered by `drop`.
const arc = (tier: Tier, from: number, to: number, drop = 0, steps = ARCH_STEPS): Pt[] =>
  Array.from({ length: steps + 1 }, (_, k) => {
    const dx = from + ((to - from) * k) / steps

    return [TREE.x + dx, skirtAt(tier, dx) + drop]
  })

// How far from the trunk a tier's edge crosses the skirt above it, lowered by `drop`.
const crossing = (tier: Tier, above: Tier, drop = 0): number => {
  const reach = (y: number) => (tier.half * (y - tier.apex)) / (tier.bottom - tier.apex)
  let dx = reach(above.bottom + drop)
  for (let k = 0; k < 6; k++) {
    dx = reach(skirtAt(above, dx) + drop)
  }

  return dx
}

// How round a tier's outer tips are.
const tipRadius = (tier: Tier) => 3 + tier.half * 0.07

// A corner rounded off with a circular arc, from `cut` before it to `cut` after.
const roundCorner = (prev: Pt, corner: Pt, next: Pt, cut: number): Pt[] => {
  const [cx, cy] = corner
  const lengths = [Math.hypot(prev[0] - cx, prev[1] - cy), Math.hypot(next[0] - cx, next[1] - cy)] as const
  const [ux, uy] = [(prev[0] - cx) / lengths[0], (prev[1] - cy) / lengths[0]]
  const [wx, wy] = [(next[0] - cx) / lengths[1], (next[1] - cy) / lengths[1]]
  const d = Math.min(cut, lengths[0] / 2, lengths[1] / 2)
  // Half the corner's inside angle; the arc's center sits on the line that splits it.
  const half = Math.acos(ux * wx + uy * wy) / 2
  const split = Math.hypot(ux + wx, uy + wy)
  const [ox, oy] = [cx + ((ux + wx) / split) * (d / Math.cos(half)), cy + ((uy + wy) / split) * (d / Math.cos(half))]
  const from = Math.atan2(cy + uy * d - oy, cx + ux * d - ox)
  const to = Math.atan2(cy + wy * d - oy, cx + wx * d - ox)
  const sweep = ((to - from + 3 * Math.PI) % (2 * Math.PI)) - Math.PI
  const radius = d * Math.tan(half)

  return Array.from({ length: ROUND_STEPS + 1 }, (_, k) => {
    const angle = from + (sweep * k) / ROUND_STEPS

    return [ox + radius * Math.cos(angle), oy + radius * Math.sin(angle)]
  })
}

const shelterOf = (i: number): Shelter => {
  if (i === 0) {
    return { start: 0, open: 0 }
  }
  const tier = tierAt(i)
  const above = tierAt(i - 1)

  return { start: crossing(tier, above) / tier.half, open: above.half / tier.half }
}

// Edge snow as stacked layers, each from its start out to the tip: faint under the tier
// above, stacking to full white where its skirt ends. The top tier is all open sky.
export const edgeSnowSteps = (i: number): readonly { from: number; alpha: number }[] => {
  if (i === 0) {
    return [{ from: 0, alpha: 1 }]
  }
  const { start, open } = shelterOf(i)

  return Array.from({ length: FADE_STEPS }, (_, k) => ({
    from: start + ((open - start) * (k + 1)) / FADE_STEPS,
    alpha: 1 / (FADE_STEPS - k),
  }))
}

// One side's edge snow, cut to begin partway along the edge. Every cut shares one
// underside, so stacked layers line up.
const edgeStrip = (tier: Tier, side: Side, depth: number, { start, open }: Shelter) => {
  const rise = tier.bottom - tier.apex
  const length = Math.hypot(tier.half, rise)
  const [inX, inY] = [(-side * rise) / length, tier.half / length]
  const along = (p: number, inward: number): Pt => [
    TREE.x + side * tier.half * p + inX * inward,
    tier.apex + rise * p + inY * inward,
  ]
  // Thinner where the tier above shelters it and toward the apex; every other drip shorter.
  const thickness = (p: number) => Math.min(1, p / 0.25) * (p >= open ? 1 : 0.35 + (0.65 * (p - start)) / (open - start))
  const underside = Array.from({ length: DRIPS }, (_, k) => {
    const p = start + ((1 - start) * k) / DRIPS
    const [x, y] = along(p, depth * thickness(p) * (k % 2 ? 0.7 : 1))

    return { p, at: [x, Math.min(y, tier.bottom + depth * 0.2)] as Pt }
  })
  // The underside where a cut begins: on the line between the drips either side of it.
  const undersideAt = (p: number): Pt => {
    const k = underside.findIndex(drip => drip.p > p)
    const before = underside[k - 1]
    const after = underside[k]
    if (before === undefined || after === undefined) {
      return along(p, 0)
    }
    const f = (p - before.p) / (after.p - before.p)

    return [before.at[0] + (after.at[0] - before.at[0]) * f, before.at[1] + (after.at[1] - before.at[1]) * f]
  }

  // Wrapped round the branch tip, hanging a little under it.
  const lump: Pt = [TREE.x + side * (tier.half - depth * 0.8), tier.bottom + depth * 0.3]
  const tip = roundCorner(along(0, -2), along(1 + 4 / length, -2), lump, tipRadius(tier) + 2)

  return (from: number): Pt[] => [
    along(from, -2),
    ...tip,
    lump,
    ...underside
      .filter(drip => drip.p > from)
      .reverse()
      .map(drip => drip.at),
    undersideAt(from),
  ]
}

const edgeSnow = (i: number, share: number, onlyFull: boolean, cls: string): string =>
  ([-1, 1] as const)
    .map(side => {
      const tier = tierAt(i)
      const strip = edgeStrip(tier, side, tier.half * share, shelterOf(i))

      return edgeSnowSteps(i)
        .filter(({ alpha }) => !onlyFull || alpha === 1)
        .map(({ from, alpha }) => {
          const faint = alpha < 1 ? ` fill-opacity="${Math.round(alpha * 100) / 100}"` : ''

          return `<polygon${cls}${faint} points="${pts(strip(from))}"/>`
        })
        .join('')
    })
    .join('')

const capPoints = ({ apex, bottom, half }: Tier, share: number): string => {
  const { x } = TREE
  const d = (bottom - apex) * share
  const w = half * share

  return pts([[x, apex - 3], [x + w + 3, apex + d], [x + w * 0.5, apex + d * 0.78], [x, apex + d * 1.04], [x - w * 0.5, apex + d * 0.8], [x - w - 3, apex + d]])
}

// The shadow the tier above's skirt casts on this tier, following its arch and trimmed to
// this tier's edges.
const skirtShade = (i: number): string => {
  if (i === 0) {
    return ''
  }
  const tier = tierAt(i)
  const above = tierAt(i - 1)
  const top = crossing(tier, above)

  return SHADE_BANDS.map(depth => {
    const bottom = crossing(tier, above, depth)

    return `<polygon class="tier-shade" fill-opacity=".22" points="${pts([...arc(above, -top, top), ...arc(above, bottom, -bottom, depth)])}"/>`
  }).join('')
}

// A tier: a sharp peak, rounded tips, and an arched skirt between them.
const tierShape = (tier: Tier): string => {
  const { half } = tier
  const peak: Pt = [TREE.x, tier.apex]
  const skirtPt = (dx: number): Pt => [TREE.x + dx, skirtAt(tier, dx)]
  const inner = 0.75 * half
  const leftTip = roundCorner(peak, skirtPt(-half), skirtPt(-inner), tipRadius(tier))
  const rightTip = roundCorner(skirtPt(inner), skirtPt(half), peak, tipRadius(tier))
  const steps = (ARCH_STEPS * 3) / 4

  return (
    `<polygon class="tier" points="${pts([peak, ...leftTip, ...arc(tier, -inner, inner, 0, steps), ...rightTip])}"/>` +
    `<polygon class="tree-dark" points="${pts([peak, ...arc(tier, 0, inner, 0, steps / 2), ...rightTip])}"/>`
  )
}

// The big evergreen: six tiers drawn from the bottom up, each arched skirt hanging over the one below.
// Each skirt shades the tier below; snow gathers along the edges as the fill grows, and the
// top tier wears a cap.
export const treeMarkup = (view: PileView, parts: Parts): string => {
  const { x, height } = TREE
  const frac = capFractionAt(view.fill)
  const share = edgeSnowAt(view.fill)
  const isCompact = view.transition === 'scatter' && view.fromFill > view.fill
  if (isCompact) {
    blowCss(parts)
  }
  const tiers = Array.from({ length: TREE.tiers }, (_, k) => {
    const i = TREE.tiers - 1 - k
    const tier = tierAt(i)
    const cap = i === 0 ? `<polygon class="cap" data-depth="${frac}" points="${capPoints(tier, frac)}"/>` : ''

    return tierShape(tier) + edgeSnow(i, share, false, ' class="edge-snow"') + skirtShade(i) + cap
  })
  // Only the open-sky snow blows off; what's sheltered stays put.
  const blown = isCompact
    ? Array.from({ length: TREE.tiers }, (_, i) => {
        const cap = i === 0 ? `<polygon points="${capPoints(tierAt(0), capFractionAt(view.fromFill))}"/>` : ''

        return `<g class="blow" style="animation-delay:${r(0.1 + i * 0.08)}s">${edgeSnow(i, edgeSnowAt(view.fromFill), true, '')}${cap}</g>`
      })
    : []

  return `<g class="tree"><rect class="trunk" x="${x - 16}" y="${r(GROUND_Y - height * 0.12)}" width="32" height="${r(height * 0.12)}"/>${tiers.join('')}${blown.join('')}</g>`
}
