import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiFetch } from '../api/base'
import { listWatches, prepareWatchSearch } from '../api/watches'
import { notify } from '../lib/notify'
import { trackVisit } from '../api/visit'

// Ссылка из сообщения бота «Open in Overwatch»: t.me/…?startapp=<метка>. Telegram отдаёт метку в
// initDataUnsafe.start_param; обрабатываем один раз при запуске.
//   l<ref> — сообщение о лоте (14.12.2026): Search на этом лоте — его коллекция и модель,
//            список прокручен к нему, карточка подсвечена (CollectionListings, state.focus);
//   h<ref> — то же, и сразу открыта история продаж этого лота (25.12.2026);
//   w<id>  — сообщение без лота (Floor drop): Search на поиске этой слежки.
let handled = false

export default function StartParam() {
  const navigate = useNavigate()
  useEffect(() => {
    if (handled) return
    handled = true
    const start = window.Telegram?.WebApp?.initDataUnsafe?.start_param || ''
    if (/^[lwh]/.test(start)) trackVisit('page', 'alert')     // 15.12: пришёл из сообщения бота
    const lotRef = /^[lh]([0-9a-f]{12})$/.exec(start)
    if (lotRef) {
      apiFetch(`/lot/${lotRef[1]}`)
        .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then(lot => {
          // 14.12 (владелец): только модель, без фона — видно лот среди всех лотов своей модели.
          // Это временный просмотр: сохранённый поиск человека (api/savedSearch) не трогаем
          // лот могли уже купить — его история продаж открывается всё равно
          const sales = lot.price && { name: lot.name, model: lot.model, price_ton: lot.price, attributes: { Backdrop: lot.backdrop } }
          navigate('/search', { state: { focus: lot.addr, focusCol: lot.collection, focusModels: lot.model ? [lot.model] : [], focusSales: start[0] === 'h' ? sales : null } })
        })
        .catch(() => notify('This lot is no longer known — open the collection in Search'))
      return
    }
    // 15.12: из ответа бота на Start (Portfolio ждал, пока человек нажмёт Start) — сразу в Portfolio
    if (start === 'sniper') { navigate('/equipment', { state: { sniper: true } }); return }     // сигнал ALERT
    if (start === 'portfolio') { navigate('/hq'); return }
    const m = /^w(\d+)$/.exec(start)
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
