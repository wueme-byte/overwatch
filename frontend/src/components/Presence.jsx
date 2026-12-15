import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { pingHere } from '../api/visit'
import { isAppActive } from '../lib/appActive'
import { hereDetail, onHereDetail } from '../lib/here'

// «Я тут» (15.12.2026): пока приложение на экране, раз в EVERY мс — отметка на сервере (presence.py),
// сразу — при смене экрана и коллекции. Свёрнуто или скрыто — молчим: человек ушёл.
const EVERY = 30_000
const SCREENS = { '': 'home', '/hq': 'portfolio', '/search': 'search', '/equipment': 'equipment', '/themes': 'themes', '/status': 'status' }

export default function Presence() {
  const { pathname } = useLocation()
  useEffect(() => {
    const screen = SCREENS[pathname.replace(/\/+$/, '')] || 'app'
    const ping = () => { if (isAppActive()) pingHere(screen, screen === 'search' ? hereDetail() : null) }
    ping()
    const timer = setInterval(ping, EVERY)
    const off = onHereDetail(ping)
    return () => { clearInterval(timer); off() }
  }, [pathname])
  return null
}
