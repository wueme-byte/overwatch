import { useEffect, useState } from 'react'
import { FAILED, notify } from '../../lib/notify'
import { canWatch, clearHits, listHits } from '../../api/watches'
import { fmt, toolOf } from './watchLine'

// Последние срабатывания слежек (шаг 10 чек-листа уведомлений) — в самом низу Equipment
// (12.12, решение пользователя). Тап — открыть лот.
// CLEAR (25.12) — список очищен, блок пропадает до следующей находки.

const MONO = "'JetBrains Mono', ui-monospace, monospace"

function ago(t) {
  const s = Math.max(0, Date.now() / 1000 - t)
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

function openLink(url) {
  const tg = window.Telegram?.WebApp
  if (tg?.openLink) tg.openLink(url)
  else window.open(url, '_blank', 'noopener')
}

export default function RecentHits() {
  const [hits, setHits] = useState(null)
  const allowed = canWatch()

  useEffect(() => {
    if (!allowed) return
    let alive = true
    listHits().then(r => alive && setHits(r.items)).catch(() => alive && setHits([]))
    return () => { alive = false }
  }, [allowed])

  // убираем сразу; не сохранилось — возвращаем и говорим
  function clear() {
    setHits([])
    clearHits(hits[0].t).catch(() => { setHits(hits); notify(FAILED) })
  }

  if (!hits?.length) return null
  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '4px 0 -6px' }}>
        <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)' }}>RECENT HITS</span>
        <button className="eq-clear" onClick={clear} aria-label="Clear recent hits">CLEAR</button>
      </div>
      <div style={{ flexShrink: 0, borderRadius: 12, border: '1px solid rgba(255,255,255,.08)', overflow: 'hidden' }}>
        {hits.slice(0, 8).map((h, i) => {
          const c = toolOf(h).color
          return (
            <button key={`${h.t}-${i}`} onClick={() => h.url && openLink(h.url)} style={{
              width: '100%', padding: '9px 12px', display: 'flex', alignItems: 'center', gap: 10, cursor: 'pointer',
              background: 'none', border: 0, borderTop: i ? '1px solid rgba(255,255,255,.06)' : 0,
              textAlign: 'left', fontFamily: 'inherit', color: '#fff',
            }}>
              <i aria-hidden="true" style={{ width: 6, height: 6, flex: 'none', borderRadius: '50%', background: c }} />
              <span style={{ flex: 1, minWidth: 0, fontSize: 12.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{h.name}</span>
              <b style={{ font: `700 12px ${MONO}` }}>{fmt(h.price)}</b>
              <span style={{ width: 62, textAlign: 'right', fontSize: 11, color: 'rgba(255,255,255,.45)' }}>{ago(h.t)}</span>
            </button>
          )
        })}
      </div>
    </>
  )
}
