import { useEffect, useRef, useState } from 'react'
import { fetchCollections } from '../../api/collections'
import useSheetDrag from '../../hooks/useSheetDrag'
import RarePreview from './RarePreview'
import ModelPicker from './ModelPicker'
import Emblem from './Emblem'
import CollectionPicker from './CollectionPicker'
import { TOOL_INFO } from './toolInfo'
import { formOfWatch } from './watchForm'
import ConfirmDelete from './ConfirmDelete'
import { notify } from '../../lib/notify'

// Шторка настроек инструмента (11.12.2026): как «Overwatch this search», только в цвете
// инструмента. Поля — из toolInfo.js (config). Смахнуть вниз — закрыть (useSheetDrag).
// Сервера у этих инструментов пока нет: «Deploy» сохраняет настройки (Equipment → localStorage)
// и включает инструмент; присылать он начнёт, когда для него появится наблюдатель.

const MONO = "'JetBrains Mono', ui-monospace, monospace"
let colsCache = null

function initial(fields, saved) {
  const v = {}
  for (const f of fields) {
    // «All collections» — старая настройка Arbitrage (до 12.12): теперь коллекцию выбирают
    if (saved && saved[f.key] !== undefined && saved[f.key] !== 'All collections') v[f.key] = saved[f.key]
    else if (f.type === 'collection') v[f.key] = ''
    else if (f.type === 'price') v[f.key] = ''
    else if (f.type === 'rarest') v[f.key] = false
    else if (f.type === 'models') v[f.key] = []
    else v[f.key] = f.value
  }
  return v
}

export default function ToolConfig({ t, saved, editing = null, onClose, onDeploy, onDelete }) {
  const fields = TOOL_INFO[t.id].config
  const live = !!TOOL_INFO[t.id].server
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // EDIT (14.12): поля — настройки этой слежки; иначе — то, что человек выбирал в прошлый раз
  const [v, setV] = useState(() => initial(fields, editing ? formOfWatch(editing) : saved))
  const [asking, setAsking] = useState(false)       // «удалить эту слежку?»
  const [help, setHelp] = useState(null)       // у какого поля открыта подсказка «i»
  const [cols, setCols] = useState(colsCache || [])
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)

  useEffect(() => {
    if (colsCache) return
    let alive = true
    fetchCollections().then(list => { colsCache = list; if (alive) setCols(list) })
      .catch(() => alive && notify('Couldn’t load collections — close and open this again'))
    return () => { alive = false }
  }, [])

  // Deploy: у инструментов с сервером — создаём слежку (ошибку показываем здесь же)
  async function deploy() {
    setBusy(true)
    setError('')
    try {
      await onDeploy(v)
    } catch (e) {
      setError(e.status === 409 ? 'You already have 5 overwatches — remove one first' : (e.message || 'Something went wrong'))
      setBusy(false)
    }
  }

  const c = t.color
  const set = (k, val) => setV(prev => ({ ...prev, [k]: val }))
  const toggleIn = (k, opt) => set(k, v[k].includes(opt) ? v[k].filter(x => x !== opt) : [...v[k], opt])
  const ready = fields.every(f =>
    f.type === 'collection' ? !!v[f.key]
      : f.type === 'multi' ? v[f.key].length > 0
        : f.type === 'price' ? Number(String(v[f.key]).replace(',', '.')) > 0
          : f.type === 'rarest' ? v[f.key] === true : true)

  const chip = (label, active, onClick) => (
    <button key={label} onClick={onClick} aria-pressed={active} className="eq-chip"
      style={active ? { background: `${c}29`, borderColor: `${c}99`, color: '#fff' } : undefined}>{label}</button>
  )

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 60 }}>
      <button ref={backdropRef} aria-label="Close" onClick={onClose}
        style={{ position: 'absolute', inset: 0, border: 0, background: 'rgba(0,0,0,.6)' }} />
      <div ref={sheetRef} className="eq-sheet" style={{ '--c': c }}>
        <i aria-hidden="true" style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.2)' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {/* 13.12: живая эмблема, как на плитке инструмента (был старый значок из tools.js) */}
          <Emblem t={t} size={28} live />
          <b style={{ fontSize: 20 }}>{t.name}</b>
          <span style={{ marginLeft: 'auto', font: `700 10px ${MONO}`, letterSpacing: '.12em', color: c }}>{editing ? 'EDIT' : 'CONFIG'}</span>
        </div>

        {fields.map(f => (
          <div key={f.key} style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ font: `700 10px ${MONO}`, letterSpacing: '.14em', color: 'rgba(255,255,255,.45)', textTransform: 'uppercase' }}>{f.label}</span>
              {/* 13.12: «i» — что значит поле, на простом примере (toolInfo: info) */}
              {f.info && (
                <button className="eq-qbtn" aria-label={`What is ${f.label}?`} aria-expanded={help === f.key}
                  onClick={() => setHelp(h => (h === f.key ? null : f.key))}
                  style={help === f.key ? { borderColor: c, color: c } : undefined}>i</button>
              )}
            </div>
            {f.info && help === f.key && (
              <p className="eq-help" style={{ borderColor: `${c}66` }}>{typeof f.info === 'function' ? f.info(v[f.key]) : f.info}</p>
            )}
            {f.type === 'collection' && (
              <CollectionPicker cols={cols} value={v[f.key]} onChange={name => set(f.key, name)} color={c} label={f.label} />
            )}
            {f.type === 'models' && (
              <ModelPicker key={v[f.of]} collection={v[f.of]} value={v[f.key]} onChange={ms => set(f.key, ms)} color={c} />
            )}
            {f.type === 'rarest' && (
              <RarePreview key={v[f.of]} collection={v[f.of]} onChange={ok => set(f.key, ok)} color={c} />
            )}
            {/* labels — что написать на кнопке вместо значения (13.12: «+40%», «301301 · 218218») */}
            {f.type === 'chips' && <div className="eq-chips">{f.options.map(o => chip(f.labels?.[o] ?? o, v[f.key] === o, () => set(f.key, o)))}</div>}
            {f.type === 'multi' && <div className="eq-chips">{f.options.map(o => chip(f.labels?.[o] ?? o, v[f.key].includes(o), () => toggleIn(f.key, o)))}</div>}
            {f.type === 'price' && (
              <label className="eq-select" style={{ maxWidth: 160 }}>
                <input value={v[f.key]} onChange={e => set(f.key, e.target.value)} inputMode="decimal" placeholder="0.00" aria-label={f.label} />
                <span>TON</span>
              </label>
            )}
          </div>
        ))}

        <button disabled={!ready || busy} onClick={deploy} className="eq-deploy"
          style={ready ? { background: c } : undefined}>{busy ? 'Saving…' : editing ? 'Save' : `Deploy ${t.name}`}</button>
        {editing && (
          <button onClick={() => setAsking(true)} className="eq-sheet-del">Delete this watch</button>
        )}
        {asking && (
          <ConfirmDelete tool={t} collection={editing.collection} onCancel={() => setAsking(false)}
            onConfirm={() => { setAsking(false); onDelete() }} />
        )}
        <span style={{ textAlign: 'center', fontSize: 12, lineHeight: 1.4, color: 'rgba(255,255,255,.45)' }}>
          {live ? 'Checked every 30 s · the bot pings you in Telegram'
            : `Your setup is saved — ${t.name} starts pinging you as soon as it goes live`}
        </span>
        {error && <span role="alert" style={{ textAlign: 'center', fontSize: 13, color: '#fca5a5' }}>{error}</span>}
      </div>
    </div>
  )
}
