import type { PileView } from '../../types'

const shown = (percent: number | null) => (percent === null ? '—' : `${percent}%`)

// What every season's sign says: the gauge's percent, its caption, and the whole window's under it.
export const signWords = (view: Pick<PileView, 'percent' | 'fullWindow'>) => ({
  numerals: shown(view.percent),
  caption: view.fullWindow === null ? 'CONTEXT' : 'TO COMPACT',
  small: view.fullWindow === null ? null : `${shown(view.fullWindow.percent)} of window`,
})
