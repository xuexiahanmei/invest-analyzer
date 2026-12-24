import type { Timeframe } from './tradePlan'

// Mirrors backend/app/schemas/schedule.py.

export type Weekday = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun'

export type Schedule =
  | { type: 'weekly'; days: Weekday[]; /** "HH:MM" */ time: string; timezone: string }
  /** Every N hours counted from midnight UTC. */
  | { type: 'interval'; hours: number }
  /** run_at is wall-clock time in `timezone`, "YYYY-MM-DDTHH:MM". */
  | { type: 'once'; run_at: string; timezone: string }

export type Task =
  | {
      kind: 'analysis'
      market: string
      strategy: string
      model: string | null
      /** null = the market's watchlist */
      symbols: string[] | null
      interval: Timeframe
      data_source: string | null
      indicators: string[] | null
    }
  | {
      kind: 'trade_plan'
      symbols: string[]
      interval: Timeframe
      strategy: string
      model: string | null
      data_source: string | null
    }
  | { kind: 'portfolio_refresh' }
  | { kind: 'scorecard_refresh' }
  | { kind: 'vcp_scan' }

export interface JobInput {
  name: string
  enabled: boolean
  /** Run once later if its time passed while the backend was off. */
  catch_up: boolean
  schedule: Schedule
  task: Task
}

/** queued = its turn comes after the other jobs that were due at the same time. */
export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'skipped'
export type RunTrigger = 'schedule' | 'catch_up' | 'manual'

export interface JobRun {
  id: number
  job_id: number
  job_name: string
  trigger: RunTrigger
  status: RunStatus
  /** What it produced, or why it failed or was skipped. */
  message: string | null
  scheduled_for: string
  started_at: string
  finished_at: string | null
}

export interface Job extends JobInput {
  id: number
  /** UTC; null while disabled. */
  next_run_at: string | null
  last_run: JobRun | null
}
