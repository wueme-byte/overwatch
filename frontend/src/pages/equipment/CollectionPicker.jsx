import { useEffect, useMemo, useState } from 'react'
import CollectionCard from '../search/components/CollectionCard'
import useBackButton from '../../hooks/useBackButton'
import { POPUP } from '../../lib/backStack'

// Выбор коллекции в настройках инструмента (13.12.2026): вместо системного списка — свой
// экран в стиле Overwatch: те же карточки, что в Search (без линии графика), и поиск.
// Картинки грузятся, только когда карточка видна.

const MONO = "'JetBrains Mono', ui-monospace, monospace"

function Avatar({ col, size }) {
  const [ok, setOk] = useState(!!col?.image)
  const initials = (col?.name || '').split(' ').slice(0, 2).map(w => w[0]?.toUpperCase()).join('')
  return (
    <span style={{
      width: size, height: size, flex: 'none', borderRadius: size > 40 ? 14 : 9, overflow: 'hidden',
      background: 'rgba(255,255,255,.06)', display: 'flex', alignItems: 'center', justifyContent: 'center',
      color: 'rgba(255,255,255,.5)', font: `700 ${Math.round(size / 3)}px 'Manrope Variable', Manrope, sans-serif`,
    }}>
      {ok
        ? <img src={col.image} alt="" width={size} height={size} loading="lazy" decoding="async" referrerPolicy="no-referrer"
            onError={() => setOk(false)} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
        : initials}
    </span>
  )
}

// text — надписи на языке настройки (21.12: RU/UK в ToolConfig); без него — английский
export default function CollectionPicker({ cols, value, onChange, color, label, text = {} }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const current = cols.find(c => c.name === value)
  const shown = useMemo(() => {
    const s = q.trim().toLowerCase()
    return s ? cols.filter(c => c.name.toLowerCase().includes(s)) : cols
  }, [cols, q])

  useEffect(() => {
    if (!open) return
    const onKey = e => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])
  useBackButton(() => setOpen(false), POPUP, open)

  function pick(name) {
    onChange(name)
    setOpen(false)
    setQ('')
  }

  return (
    <>
      <button className="eq-colbtn" onClick={() => setOpen(true)} aria-label={label}
        style={value ? { borderColor: `${color}80` } : undefined}>
        {current ? <Avatar col={current} size={30} /> : <span className="eq-colbtn-empty" style={{ borderColor: `${color}66`, color }}>+</span>}
        <b style={{ flex: 1, textAlign: 'left', color: value ? '#fff' : 'rgba(255,255,255,.5)' }}>{value || text.pickCollection || 'Pick a collection'}</b>
        <span aria-hidden="true" style={{ color: 'rgba(255,255,255,.45)' }}>›</span>
      </button>

      {open && (
        <div className="eq-colpick" style={{ '--c': color }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <button className="eq-colpick-back" onClick={() => setOpen(false)} aria-label="Back">‹</button>
            <span style={{ font: `700 11px ${MONO}`, letterSpacing: '.16em', color }}>COLLECTION</span>
            <span style={{ marginLeft: 'auto', font: `700 11px ${MONO}`, color: 'rgba(255,255,255,.4)' }}>{shown.length}</span>
          </div>
          <label className="eq-select" style={{ height: 44 }}>
            <span aria-hidden="true">⌕</span>
            <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search collection" aria-label="Search collection" />
            {q && <button onClick={() => setQ('')} aria-label="Clear" style={{ background: 'none', border: 0, color: 'rgba(255,255,255,.5)', fontSize: 16 }}>×</button>}
          </label>
          <div className="eq-colgrid">
            {shown.map(c => (
              <div key={c.address || c.name} className="eq-colcell"
                style={c.name === value ? { boxShadow: `0 0 0 2px ${color}`, background: `${color}1f` } : undefined}>
                <CollectionCard col={c} isNew={c.is_new === true} noTrend onClick={() => pick(c.name)} />
              </div>
            ))}
            {!shown.length && <p style={{ gridColumn: '1 / -1', color: 'rgba(255,255,255,.5)', textAlign: 'center' }}>{text.nothing || 'Nothing found'}</p>}
          </div>
        </div>
      )}
    </>
  )
}
