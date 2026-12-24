import type { RunStatus } from '@/types/schedule'
import { RUN_STATUS_BADGE } from './describe'

export function RunBadge({ status }: { status: RunStatus }) {
  const { label, cls } = RUN_STATUS_BADGE[status]
  return <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${cls}`}>{label}</span>
}
