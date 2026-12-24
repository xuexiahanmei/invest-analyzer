import type { IndicatorInfo } from '@/types/analysis'

/** Checkboxes for the indicators fed to the AI. */
export function IndicatorPicker({ indicators, value, onChange }: {
  indicators: IndicatorInfo[]
  /** null = untouched: follow the backend's defaults, even if they change later. */
  value: string[] | null
  onChange: (value: string[]) => void
}) {
  if (indicators.length === 0) return null
  const active = value ?? indicators.filter((i) => i.default).map((i) => i.name)
  const toggle = (name: string) =>
    onChange(active.includes(name) ? active.filter((n) => n !== name) : [...active, name])

  return (
    <div>
      <div className="mb-1 text-xs text-slate-400">技術指標(勾選的計算結果會餵給 AI;收盤價恆提供)</div>
      <div className="flex flex-wrap gap-x-4 gap-y-2">
        {indicators.map((ind) => (
          <label
            key={ind.name}
            title={ind.description}
            className="flex cursor-pointer items-center gap-1.5 text-sm text-slate-300"
          >
            <input
              type="checkbox"
              className="accent-blue-600"
              checked={active.includes(ind.name)}
              onChange={() => toggle(ind.name)}
            />
            {ind.label}
          </label>
        ))}
      </div>
    </div>
  )
}
