import { STRATEGY_LABEL, TIMEFRAMES } from '@/constants/labels'
import { INPUT_CLS } from '@/constants/styles'
import { dataSourceIssue } from '@/utils/market'
import type { RootInfo } from '@/types/analysis'
import type { Timeframe } from '@/types/tradePlan'
import { Field } from './Field'

// The choices behind every AI run, shared by the analysis, trade plan and
// schedule forms. The lists come from the backend; `info` is null until it answers.

interface OptionProps<T extends string = string> {
  info: RootInfo | null
  value: T
  onChange: (value: T) => void
}

export function StrategySelect({ info, value, onChange }: OptionProps) {
  const strategies = info?.strategies ?? [value]
  return (
    <Field label="策略">
      <select className={INPUT_CLS} value={value} onChange={(e) => onChange(e.target.value)}>
        {strategies.map((s) => (
          <option key={s} value={s}>
            {STRATEGY_LABEL[s] ?? s}
          </option>
        ))}
      </select>
    </Field>
  )
}

/** An empty value means the backend's default model. */
export function ModelSelect({ info, value, onChange }: OptionProps) {
  const models = info?.allowed_models ?? ['opus', 'sonnet', 'haiku']
  return (
    <Field label="模型">
      <select className={INPUT_CLS} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">預設({info?.default_model ?? 'sonnet'})</option>
        {models.map((m) => (
          <option key={m} value={m}>
            {m}
          </option>
        ))}
      </select>
    </Field>
  )
}

/** An empty value means the backend's default source. */
export function DataSourceSelect({ info, value, onChange, markets }: OptionProps & {
  /** Sources that can't serve all of these are disabled. */
  markets: string[]
}) {
  return (
    <Field label="資料來源">
      <select className={`${INPUT_CLS} max-w-56`} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">預設({info?.default_data_provider ?? 'yfinance'})</option>
        {info?.data_providers.map((p) => {
          const issue = dataSourceIssue(p, markets)
          return (
            <option key={p.name} value={p.name} disabled={issue !== ''}>
              {p.label}
              {issue && `(${issue})`}
            </option>
          )
        })}
      </select>
    </Field>
  )
}

export function TimeframeSelect({ info, value, onChange, dataSource }: OptionProps<Timeframe> & {
  /** Bar sizes this source can't serve are disabled; empty = the backend's default source. */
  dataSource: string
}) {
  const provider = info?.data_providers.find((p) => p.name === (dataSource || info.default_data_provider))
  return (
    <Field label="K 棒週期">
      <select className={INPUT_CLS} value={value} onChange={(e) => onChange(e.target.value as Timeframe)}>
        {TIMEFRAMES.map((tf) => (
          <option key={tf.value} value={tf.value} disabled={provider && !provider.intervals.includes(tf.value)}>
            {tf.label}K
          </option>
        ))}
      </select>
    </Field>
  )
}
