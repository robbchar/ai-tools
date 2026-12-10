import type { SessionContextBreakdown, SessionContextUsage } from 'claude-code'

import type { Reading } from '../types'

type CompactWindow = Pick<SessionContextBreakdown, 'isAutoCompactEnabled' | 'rawMaxTokens'>

// The gauge measures to the auto-compact window when it is smaller than the model's, else the model's.
export const gaugeFrom = (context: SessionContextUsage, compact: CompactWindow | undefined): Pick<Reading, 'live' | 'compactShare'> => {
  const window = compact?.isAutoCompactEnabled === true ? compact.rawMaxTokens : context.window

  if (window <= 0 || window >= context.window) {
    return { live: context.percent ?? null, compactShare: null }
  }

  return {
    live: context.tokens === undefined ? null : (context.tokens / window) * 100,
    compactShare: window / context.window,
  }
}

// A percent of the gauge's window as a percent of the whole; null when they are the same window.
export const wholeOf = (reading: Reading, percent: number): number | null =>
  reading.compactShare === null ? null : percent * reading.compactShare
