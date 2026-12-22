import { NavLink, Outlet } from 'react-router-dom'

// NavLink className callback: highlight the active route in blue.
const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `text-sm transition ${isActive ? 'font-semibold text-blue-400' : 'text-slate-400 hover:text-slate-200'}`

export function MainLayout() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-200">
      <header className="flex items-center justify-between border-b border-slate-800 px-6 py-3">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            <span className="text-lg font-bold">📈 invest-analyzer</span>
            <span className="text-xs text-slate-500">階段一儀表板</span>
          </div>
          <nav className="flex items-center gap-4">
            <NavLink to="/" end className={navLinkClass}>
              儀表板
            </NavLink>
            <NavLink to="/plan" className={navLinkClass}>
              交易計畫
            </NavLink>
            <NavLink to="/scorecard" className={navLinkClass}>
              計畫成績
            </NavLink>
            <NavLink to="/portfolio" className={navLinkClass}>
              模擬倉
            </NavLink>
            <NavLink to="/backtest" className={navLinkClass}>
              回測
            </NavLink>
          </nav>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
