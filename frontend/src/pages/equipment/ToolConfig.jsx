import { useEffect, useRef, useState } from 'react'
import { fetchCollections } from '../../api/collections'
import useSheetDrag from '../../hooks/useSheetDrag'
import RarePreview from './RarePreview'
import ModelPicker from './ModelPicker'
import BackdropPicker from './BackdropPicker'
import CompareBy from './CompareBy'
import Emblem from './Emblem'
import CollectionPicker from './CollectionPicker'
import { TOOL_INFO, initialLang, saveLang } from './toolInfo'
import { cfgLangOf, cfgText } from './cfgText'
import Flags from './Flags'
import MarketsField from './MarketsField'
import { formOfWatch } from './watchForm'
import ConfirmDelete from './ConfirmDelete'
import { notify } from '../../lib/notify'

// Шторка настроек инструмента (11.12.2026): как «Overwatch this search», только в цвете
// инструмента. Поля — из toolInfo.js (config). Смахнуть вниз — закрыть (useSheetDrag).
// 21.12.2026 (макет «Инструменты: проще»): поля — шаги с номерами и вопросами простыми словами,
// подсказка с примером видна всегда (была за «i»), 5 маркетов свёрнуты в одну строку,
// «Deploy» → «Start watching». Языки шторки — EN/RU/UK (cfgText.js).

let colsCache = null

function initial(fields, saved) {
  const v = {}
  for (const f of fields) {
    // «All collections» — старая настройка Arbitrage (до 12.12): теперь коллекцию выбирают
    if (saved && saved[f.key] !== undefined && saved[f.key] !== 'All collections') v[f.key] = saved[f.key]
    else if (f.type === 'collection') v[f.key] = ''
    else if (f.type === 'price') v[f.key] = ''
    else if (f.type === 'rarest') v[f.key] = false
    else if (f.type === 'models' || f.type === 'backdrops') v[f.key] = []
    else v[f.key] = f.value
  }
  return v
}

// заполнено ли поле; типов, которых здесь нет, не ждём — у них всегда есть значение
const FILLED = {
  collection: x => !!x,
  multi: x => x.length > 0,
  price: x => Number(String(x).replace(',', '.')) > 0,
  rarest: x => x === true,
}

export default function ToolConfig({ t, saved, editing = null, onClose, onDeploy, onDelete }) {
  const fields = TOOL_INFO[t.id].config
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // EDIT (14.12): поля — настройки этой слежки; иначе — то, что человек выбирал в прошлый раз
  const [v, setV] = useState(() => initial(fields, editing ? formOfWatch(editing) : saved))
  const [asking, setAsking] = useState(false)       // «удалить эту слежку?»
  const [lang, setLangState] = useState(() => cfgLangOf(initialLang()))
  const setLang = id => { setLangState(id); saveLang(id) }
  const tx = cfgText(lang)
  const [cols, setCols] = useState(colsCache || [])
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)

  useEffect(() => {
    if (colsCache) return
    let alive = true
    fetchCollections().then(list => { colsCache = list; if (alive) setCols(list) })
      .catch(() => alive && notify(tx.ui.collectionsFailed))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- коллекции грузим один раз
  }, [])

  // запуск: создаём слежку на сервере (ошибку показываем здесь же)
  async function deploy() {
    setBusy(true)
    setError('')
    try {
      await onDeploy(v)
    } catch (e) {
      setError(e.status === 409 ? tx.ui.full : (e.message || tx.ui.failed))
      setBusy(false)
    }
  }

  const c = t.color
  const set = (k, val) => setV(prev => ({ ...prev, [k]: val }))
  // другая коллекция — другие модели и фоны: прежний выбор к ней не относится
  const setCollection = name => setV(prev => (prev.collection === name ? prev
    : { ...prev, collection: name, ...(prev.models && { models: [] }), ...(t.id === 'model' && { backdrops: [] }) }))
  const toggleIn = (k, opt) => set(k, v[k].includes(opt) ? v[k].filter(x => x !== opt) : [...v[k], opt])
  const ready = fields.every(f => !FILLED[f.type] || FILLED[f.type](v[f.key]))

  const chip = (label, active, onClick) => (
    <button key={label} onClick={onClick} aria-pressed={active} className="eq-chip"
      style={active ? { background: `${c}29`, borderColor: `${c}99`, color: '#fff' } : undefined}>{label}</button>
  )
  const idleText = editing ? tx.ui.save : tx.ui.start
  const visible = fields.filter(f => !f.when || f.when(v))
  const steps = visible.filter(f => f.key !== 'markets')

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 60 }}>
      <button ref={backdropRef} aria-label="Close" onClick={onClose}
        style={{ position: 'absolute', inset: 0, border: 0, background: 'rgba(0,0,0,.6)' }} />
      <div ref={sheetRef} className="eq-sheet" style={{ '--c': c }}>
        <i aria-hidden="true" style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.2)' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {/* 13.12: живая эмблема, как на плитке инструмента (был старый значок из tools.js) */}
          <Emblem t={t} size={28} live />
          <b style={{ fontSize: 20, flex: 1 }}>{t.name}</b>
          <Flags short lang={lang} onPick={setLang} />
        </div>

        {visible.map(f => {
          const ft = tx.field(t.id, f.key)
          const hint = typeof ft.hint === 'function' ? ft.hint(v[f.key], v) : ft.hint
          if (f.key === 'markets') {
            return <MarketsField key={f.key} label={ft.label} options={f.options} value={v[f.key]} onChange={m => set(f.key, m)} color={c} ui={tx.ui} />
          }
          const n = steps.indexOf(f) + 1
          return (
            <div key={f.key} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                <b className="eq-step-n" style={{ color: c, background: `${c}26` }}>{n}</b>
                <b style={{ flex: 1, fontSize: 14.5, fontWeight: 800 }}>{ft.label}</b>
              </div>
              {f.type === 'collection' && (
                <CollectionPicker cols={cols} value={v[f.key]} onChange={setCollection} color={c} label={ft.label} text={tx.ui} />
              )}
              {f.type === 'models' && (
                <ModelPicker key={v[f.of]} collection={v[f.of]} value={v[f.key]} onChange={ms => set(f.key, ms)} color={c} text={tx.ui} />
              )}
              {f.type === 'seg' && <CompareBy options={f.options} labels={ft.labels} value={v[f.key]} onChange={o => set(f.key, o)} />}
              {f.type === 'backdrops' && (
                <BackdropPicker key={v[f.of]} collection={v[f.of]} value={v[f.key]} onChange={bs => set(f.key, bs)} text={tx.ui} />
              )}
              {f.type === 'rarest' && (
                <RarePreview key={v[f.of]} collection={v[f.of]} onChange={ok => set(f.key, ok)} color={c} text={tx.ui} />
              )}
              {/* labels — что написать на кнопке вместо значения («+40%», «301301 · 218218», «1 час») */}
              {f.type === 'chips' && <div className="eq-chips">{f.options.map(o => chip(ft.labels?.[o] ?? o, v[f.key] === o, () => set(f.key, o)))}</div>}
              {f.type === 'multi' && <div className="eq-chips">{f.options.map(o => chip(ft.labels?.[o] ?? o, v[f.key].includes(o), () => toggleIn(f.key, o)))}</div>}
              {f.type === 'price' && (
                <label className="eq-select" style={{ maxWidth: 160 }}>
                  <input value={v[f.key]} onChange={e => set(f.key, e.target.value)} inputMode="decimal" placeholder="0.00" aria-label={ft.label} />
                  <span>GRAM</span>
                </label>
              )}
              {/* 21.12: пример под выбором виден всегда (раньше — по кнопке «i») */}
              {hint && <span className="eq-hint" style={{ color: typeof ft.hint === 'function' ? c : undefined }}>{hint}</span>}
            </div>
          )
        })}

        {/* ошибка — над кнопкой: под ней её не видно, когда шторка длинная */}
        {error && <span role="alert" className="eq-err">{error}</span>}
        <button disabled={!ready || busy} onClick={deploy} className="eq-deploy"
          style={ready ? { background: c } : undefined}>{busy ? tx.ui.saving : idleText}</button>
        {editing && (
          <button onClick={() => setAsking(true)} className="eq-sheet-del">{tx.ui.del}</button>
        )}
        {asking && (
          <ConfirmDelete tool={t} collection={editing.collection} onCancel={() => setAsking(false)}
            onConfirm={() => { setAsking(false); onDelete() }} />
        )}
        <span style={{ textAlign: 'center', fontSize: 12, lineHeight: 1.4, color: 'rgba(255,255,255,.45)' }}>{tx.ui.foot}</span>
      </div>
    </div>
  )
}
