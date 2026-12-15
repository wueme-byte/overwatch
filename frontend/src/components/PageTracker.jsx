import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { trackVisit } from '../api/visit'

// Куда человек доходит (15.12.2026): Portfolio, Equipment, Themes — в статистику (stats.py, event 'page').
// Search не пишем отдельно — там и так пишется каждая открытая коллекция.
const PAGES = { '/hq': 'portfolio', '/equipment': 'equipment', '/themes': 'themes' }

export default function PageTracker() {
  const { pathname } = useLocation()
  useEffect(() => {
    const page = PAGES[pathname.replace(/\/+$/, '')]
    if (page) trackVisit('page', page)
  }, [pathname])
  return null
}
