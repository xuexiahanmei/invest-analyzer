import { createBrowserRouter } from 'react-router-dom'
import { MainLayout } from '@/layouts/MainLayout'
import Dashboard from '@/pages/Dashboard'
import Portfolio from '@/pages/Portfolio'
import Scan from '@/pages/Scan'
import Schedule from '@/pages/Schedule'

export const router = createBrowserRouter([
  {
    element: <MainLayout />,
    children: [
      { path: '/', element: <Dashboard /> },
      { path: '/portfolio', element: <Portfolio /> },
      // Lazy: keeps lightweight-charts out of the initial bundle.
      {
        path: '/backtest',
        lazy: async () => ({ Component: (await import('@/pages/Backtest')).default }),
      },
      {
        path: '/plan',
        lazy: async () => ({ Component: (await import('@/pages/TradePlan')).default }),
      },
      {
        path: '/scorecard',
        lazy: async () => ({ Component: (await import('@/pages/Scorecard')).default }),
      },
      { path: '/scan', element: <Scan /> },
      { path: '/schedule', element: <Schedule /> },
    ],
  },
])
