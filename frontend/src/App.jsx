import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import Home from './pages/home'
import Search from './pages/search'
import Themes from './pages/themes'
import Equipment from './pages/equipment'
import DesktopBlock from './pages/desktop'
import Maintenance from './pages/maintenance'
import { checkAccess } from './api/access'
import ErrorBoundary from './components/ErrorBoundary'
import StartParam from './components/StartParam'
import PageTracker from './components/PageTracker'
import Presence from './components/Presence'
import Toaster from './components/Toaster'

// Штаб (бета) грузится отдельным файлом: остальным пользователям он не нужен
const Hq = lazy(() => import('./pages/hq'))
// Экран состояния сервера — только владельцу (кнопка «i» на главной), тоже отдельным файлом
const Status = lazy(() => import('./pages/status'))

function isDesktop() {
  if (new URLSearchParams(window.location.search).has('dev')) return false
  const mq = window.matchMedia('(hover: hover) and (pointer: fine)')
  return mq.matches && window.innerWidth > 768
}

// П3: неизвестный адрес (опечатка, старая ссылка) — на главную, а не пустой экран
function ToHome() {
  const { search, hash } = useLocation()
  return <Navigate to={{ pathname: '/', search, hash }} replace />
}

export default function App() {
  // технические работы (routes/access.py): пока сервер не ответил — пустой тёмный экран
  const [open, setOpen] = useState(null)
  useEffect(() => { checkAccess().then(setOpen) }, [])

  if (isDesktop()) return <DesktopBlock />
  if (open === null) return <div style={{ background: '#080808', height: '100svh' }} />
  if (!open) return <Maintenance />

  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <ErrorBoundary>
        {/* «Open in Overwatch» из сообщения слежки — сразу в её поиск */}
        <StartParam />
        <PageTracker />
        <Presence />
        <Routes>
          {/* штаб открывается поверх главной: она остаётся под ним, пока штаб раскрывается кругом */}
          <Route path="/" element={<Home />}>
            <Route path="hq" element={<Suspense fallback={null}><Hq /></Suspense>} />
          </Route>
          <Route path="/search" element={<Search />} />
          <Route path="/equipment" element={<Equipment />} />
          <Route path="/themes" element={<Themes />} />
          <Route path="/status" element={<Suspense fallback={null}><Status /></Suspense>} />
          <Route path="*" element={<ToHome />} />
        </Routes>
        <Toaster />
      </ErrorBoundary>
    </BrowserRouter>
  )
}
