// Mirrors VcpReport in backend/app/schemas/response.py.

/** One stock found by the scan: broken out on `day`, or still waiting below its pivot. */
export interface VcpCandidate {
  symbol: string
  name: string
  day: string
  close: number
  /** The price to break out of. */
  pivot: number
  /** For an entry at the close (breakout) or at the pivot (still waiting). */
  stop: number
  /** Relative-strength percentile, 0-100. */
  rs: number
  /** Depth of each contraction in percent, oldest first. */
  depths_pct: number[]
  base_bars: number
  /** The day's volume over the previous 50-day average. */
  volume_ratio: number
}

export interface VcpReport {
  /** The latest run, whatever its status; the other fields come from the last successful one. */
  run: {
    status: 'running' | 'succeeded' | 'failed'
    progress: string | null
    error: string | null
    created_at: string
  } | null
  as_of: string | null
  finished_at: string | null
  universe_size: number | null
  /** Waiting below the pivot, closest first. */
  setups: VcpCandidate[]
  /** Every breakout on record, newest first. */
  breakouts: VcpCandidate[]
}
