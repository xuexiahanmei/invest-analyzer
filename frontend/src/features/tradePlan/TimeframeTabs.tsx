import { TIMEFRAMES } from '@/constants/labels'
import type { Timeframe } from '@/types/tradePlan'

export function TimeframeTabs({
  value,
  isSupported,
  onChange,
}: {
  value: Timeframe
  /** False for bar sizes the selected data source can't serve. */
  isSupported: (tf: Timeframe) => boolean
  onChange: (tf: Timeframe) => void
}) {
  return (
    <div className="flex rounded-lg bg-slate-800/60 p-1">
      {TIMEFRAMES.map((tf) => {
        const supported = isSupported(tf.value)
        const active = tf.value === value
        return (
          <button
            key={tf.value}
            onClick={() => onChange(tf.value)}
            disabled={!supported}
            title={supported ? undefined : '目前的資料來源不支援這個週期'}
            className={`rounded-md px-3 py-1 text-sm transition disabled:cursor-not-allowed disabled:opacity-30 ${
              active ? 'bg-slate-700 font-semibold text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {tf.label}
          </button>
        )
      })}
    </div>
  )
}
