import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { listWatches, prepareWatchSearch } from '../api/watches'

// Ссылка из сообщения бота «Open in Overwatch» (watcher.py): t.me/…?startapp=w<id>.
// Приложение открывается сразу в Search на поиске этой слежки — с её моделями и фонами.
// Telegram отдаёт метку в initDataUnsafe.start_param; обрабатываем один раз при запуске.
let handled = false

export default function StartParam() {
  const navigate = useNavigate()
  useEffect(() => {
    if (handled) return
    handled = true
    const m = /^w(\d+)$/.exec(window.Telegram?.WebApp?.initDataUnsafe?.start_param || '')
    if (!m) return
    listWatches()
      .then(({ items }) => {
        const w = items.find(x => x.id === Number(m[1]))
        if (!w) return
        prepareWatchSearch(w)
        navigate('/search')
      })
      .catch(() => { /* не вышло — остаёмся на главной */ })
  }, [navigate])
  return null
}
