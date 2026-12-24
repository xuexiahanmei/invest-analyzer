import { parseSymbols } from '@/utils/market'
import type { Job, JobInput, Schedule, Task, Weekday } from '@/types/schedule'
import type { Timeframe } from '@/types/tradePlan'

/**
 * The job form's fields. Every type of schedule and task has its own, so
 * switching between them and back loses nothing.
 */
export interface JobDraft {
  name: string
  enabled: boolean
  catchUp: boolean

  scheduleType: Schedule['type']
  days: Weekday[]
  time: string
  hours: number
  runAt: string
  timezone: string

  taskKind: Task['kind']
  market: string
  symbols: string
  timeframe: Timeframe
  strategy: string
  model: string // empty = backend default, like dataSource
  dataSource: string
  indicators: string[] | null
}

export const LOCAL_TIMEZONE = Intl.DateTimeFormat().resolvedOptions().timeZone

export const NEW_JOB: JobDraft = {
  name: '',
  enabled: true,
  catchUp: true,
  scheduleType: 'weekly',
  days: ['mon', 'tue', 'wed', 'thu', 'fri'],
  time: '08:00',
  hours: 4,
  runAt: '',
  timezone: LOCAL_TIMEZONE,
  taskKind: 'analysis',
  market: 'us',
  symbols: '',
  timeframe: '1d',
  strategy: 'trend_following',
  model: '',
  dataSource: '',
  indicators: null,
}

export function draftFromJob({ name, enabled, catch_up, schedule, task }: JobInput): JobDraft {
  const draft: JobDraft = {
    ...NEW_JOB,
    name,
    enabled,
    catchUp: catch_up,
    scheduleType: schedule.type,
    taskKind: task.kind,
  }
  if (schedule.type === 'weekly') Object.assign(draft, { days: schedule.days, time: schedule.time })
  if (schedule.type === 'interval') draft.hours = schedule.hours
  if (schedule.type === 'once') draft.runAt = schedule.run_at.slice(0, 16)
  if (schedule.type !== 'interval') draft.timezone = schedule.timezone

  if (task.kind === 'analysis' || task.kind === 'trade_plan') {
    draft.symbols = task.symbols?.join(', ') ?? ''
    draft.timeframe = task.interval
    draft.strategy = task.strategy
    draft.model = task.model ?? ''
    draft.dataSource = task.data_source ?? ''
  }
  if (task.kind === 'analysis') Object.assign(draft, { market: task.market, indicators: task.indicators })
  return draft
}

export function jobFromDraft(draft: JobDraft): JobInput {
  return {
    name: draft.name.trim(),
    enabled: draft.enabled,
    catch_up: draft.catchUp,
    schedule: scheduleFromDraft(draft),
    task: taskFromDraft(draft),
  }
}

function scheduleFromDraft({ scheduleType, days, time, hours, runAt, timezone }: JobDraft): Schedule {
  switch (scheduleType) {
    case 'weekly':
      return { type: 'weekly', days, time, timezone }
    case 'interval':
      return { type: 'interval', hours }
    case 'once':
      return { type: 'once', run_at: runAt, timezone }
  }
}

function taskFromDraft(draft: JobDraft): Task {
  const symbols = parseSymbols(draft.symbols)
  const run = {
    interval: draft.timeframe,
    strategy: draft.strategy,
    model: draft.model || null,
    data_source: draft.dataSource || null,
  }
  switch (draft.taskKind) {
    case 'analysis':
      return {
        kind: 'analysis',
        market: draft.market,
        symbols: symbols.length > 0 ? symbols : null,
        indicators: draft.indicators,
        ...run,
      }
    case 'trade_plan':
      return { kind: 'trade_plan', symbols, ...run }
    default:
      return { kind: draft.taskKind }
  }
}

/** The part of a job that can be saved back, e.g. to switch it on or off. */
export function toInput({ name, enabled, catch_up, schedule, task }: Job): JobInput {
  return { name, enabled, catch_up, schedule, task }
}
