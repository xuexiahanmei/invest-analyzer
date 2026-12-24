import { MARKET_LABEL, STRATEGY_LABEL, TIMEFRAME_LABEL } from '@/constants/labels'
import type { Job, RunStatus, RunTrigger, Schedule, Task, Weekday } from '@/types/schedule'

export const WEEKDAYS: { value: Weekday; label: string }[] = [
  { value: 'mon', label: '一' },
  { value: 'tue', label: '二' },
  { value: 'wed', label: '三' },
  { value: 'thu', label: '四' },
  { value: 'fri', label: '五' },
  { value: 'sat', label: '六' },
  { value: 'sun', label: '日' },
]

export const TASK_LABEL: Record<Task['kind'], string> = {
  analysis: 'AI 分析',
  trade_plan: 'AI 交易計畫',
  vcp_scan: 'VCP 選股掃描',
  portfolio_refresh: '更新模擬倉報價',
  scorecard_refresh: '更新計畫成績',
}

export const TRIGGER_LABEL: Record<RunTrigger, string> = {
  schedule: '定時',
  catch_up: '補跑',
  manual: '手動',
}

export const RUN_STATUS_BADGE: Record<RunStatus, { label: string; cls: string }> = {
  queued: { label: '排隊中', cls: 'bg-slate-800 text-amber-400' },
  running: { label: '執行中', cls: 'bg-amber-900/40 text-amber-400 animate-pulse' },
  succeeded: { label: '完成', cls: 'bg-blue-900/40 text-blue-300' },
  failed: { label: '失敗', cls: 'bg-red-900/40 text-red-400' },
  skipped: { label: '沒跑', cls: 'bg-slate-800 text-slate-400' },
}

export const isRunning = (job: Job) => job.last_run?.status === 'queued' || job.last_run?.status === 'running'

const TIMEZONE_LABEL: Record<string, string> = {
  'Asia/Taipei': '台灣時間',
  'America/New_York': '美東時間',
}

export const timezoneLabel = (timezone: string) => TIMEZONE_LABEL[timezone] ?? timezone

const timeFormat = new Intl.DateTimeFormat('zh-TW', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const runTimeFormat = new Intl.DateTimeFormat('zh-TW', {
  month: 'numeric',
  day: 'numeric',
  weekday: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

/** A run's time on the user's own clock, e.g. "12/24(週四) 05:35". */
export const fmtRunTime = (iso: string) => runTimeFormat.format(new Date(iso))

/** When an interval schedule runs on the user's own clock; it counts from midnight UTC. */
export function localRunTimes(hours: number): string[] {
  const midnight = new Date().setUTCHours(0, 0, 0, 0)
  const runs = Array.from({ length: 24 / hours }, (_, i) => midnight + i * hours * 3_600_000)
  return runs.map((time) => timeFormat.format(time)).sort()
}

function describeDays(days: Weekday[]): string {
  if (days.length === 7) return '每天'
  const labels = WEEKDAYS.filter((d) => days.includes(d.value)).map((d) => d.label)
  return labels.join('') === '一二三四五' ? '週一至週五' : `每週${labels.join('、')}`
}

export function describeSchedule(schedule: Schedule): string {
  switch (schedule.type) {
    case 'weekly':
      return `${describeDays(schedule.days)} ${schedule.time}(${timezoneLabel(schedule.timezone)})`
    case 'interval':
      return `每 ${schedule.hours} 小時`
    case 'once':
      return `${schedule.run_at.slice(0, 16).replace('T', ' ')} 一次(${timezoneLabel(schedule.timezone)})`
  }
}

export function describeTask(task: Task): string {
  const label = TASK_LABEL[task.kind]
  if (task.kind !== 'analysis' && task.kind !== 'trade_plan') return label
  const parts = [
    task.kind === 'analysis' ? (MARKET_LABEL[task.market] ?? task.market) : null,
    task.symbols?.join(', '),
    `${TIMEFRAME_LABEL[task.interval] ?? task.interval}K`,
    STRATEGY_LABEL[task.strategy] ?? task.strategy,
    task.model,
  ]
  return `${label}:${parts.filter(Boolean).join(' · ')}`
}
