import { Outlet } from 'react-router-dom'

export function MainLayout() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-200">
      <header className="flex items-center justify-between border-b border-slate-800 px-6 py-3">
        <div className="flex items-center gap-2">
          <span className="text-lg font-bold">📈 invest-analyzer</span>
          <span className="text-xs text-slate-500">階段一儀表板</span>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
