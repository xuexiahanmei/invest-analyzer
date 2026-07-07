export function Loading({ label = '載入中…' }: { label?: string }) {
  return (
    <div className="flex h-[360px] flex-col items-center justify-center gap-3 text-slate-400">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-600 border-t-blue-500" />
      <p className="text-sm">{label}</p>
    </div>
  )
}
