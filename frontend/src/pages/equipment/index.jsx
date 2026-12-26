import { lazy, Suspense, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { TOOLS } from './tools'
import '@fontsource/chakra-petch/latin-700.css'
// моноширинный — для подписей, консольных строк и окна удаления; раньше приходил только с Portfolio (12.12)
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import '@fontsource/vt323/latin-400.css'            // экранчик на кнопке Number Sniper
import ToolPicker, { ToolTile } from './ToolPicker'
import ToolConfig from './ToolConfig'
import { TOOL_INFO } from './toolInfo'
import { createWatch, deleteWatch, setToolActive, updateWatch } from '../../api/watches'
import { Fingerprint } from '../home/components/HqEntry'
import { MARKETS } from '../../lib/markets'
import useLockPage from '../../hooks/useLockPage'
import EmptyConsole from './EmptyConsole'
import StrikeEntry from './StrikeEntry'
import NumberSniperEntry from './number-sniper/Entry'
import RecentHits from './RecentHits'
import Watches from './Watches'
import { AddTool, Backdrop, Intro, TopBar } from './ScreenParts'
import { FAILED, notify } from '../../lib/notify'
import { loadPref, savePref } from '../../lib/cloudPrefs'
import { trackVisit } from '../../api/visit'
import useEquipmentData from './useEquipmentData'
import useBackButton from '../../hooks/useBackButton'
import { SCREEN } from '../../lib/backStack'
// Strike (21.12): экран грузится отдельным куском, только когда его открыли
const StrikeScreen = lazy(() => import('./StrikeScreen'))
const NumberSniperScreen = lazy(() => import('./number-sniper'))

// Equipment — инструменты, которые следят за рынком и пишут в Telegram (задумка 10.12.2026).
// Пока ни один не работает: экран показывает, что будет, с пометкой SOON. Всё бесплатно.
// Плашки — как в макете «5 · Список»; переключатель — глаз (Eye). Какие глаза открыты, пока
// помним только в браузере (ow:eq:on): когда инструменты заработают, их можно взять как выбор человека.
// Дальше здесь: «+» → выбор инструмента → его настройки → плашка в списке (макет «Equipment»).
const MONO = "'JetBrains Mono', ui-monospace, monospace"
const STORE = 'ow:eq:on'

const CFG = 'ow:eq:cfg'        // настройки инструментов (ToolConfig)
// 13.12 (п.12): оба — в облаке Telegram, на всех устройствах человека (lib/cloudPrefs.js)
// ключи синхронизирует main.jsx (syncPrefsFromCloud)

function loadOn() {
  const v = loadPref(STORE, [])
  return new Set(Array.isArray(v) ? v : [])
}
function loadCfg() {
  const v = loadPref(CFG, {})
  return v && typeof v === 'object' ? v : {}
}
const save = savePref

export default function Equipment() {
  const navigate = useNavigate()
  const [exiting, setExiting] = useState(false)
  // экран не тянется пальцем на iPhone — стрелка «назад» остаётся наверху (12.12)
  useLockPage()
  const [on, setOn] = useState(loadOn)

  const [cfg, setCfg] = useState(loadCfg)
  // «+ Добавить инструмент» (11.12, смесь макетов A и B): выбор (ToolPicker) → настройки (ToolConfig)
  const [picking, setPicking] = useState(false)
  const [selected, setSelected] = useState(null)
  const [configuring, setConfiguring] = useState(null)
  const [toast, setToast] = useState('')
  const { strike, loadStrike, numbers, setNumbers, watchItems, setWatchItems, watchMax, reloadWatches } = useEquipmentData()
  const [strikeOpen, setStrikeOpen] = useState(false)
  const location = useLocation()
  const [numbersOpen, setNumbersOpen] = useState(() => Boolean(location.state?.sniper))     // пришли по кнопке из сообщения ALERT
  // 15.12.2026: «включён» в браузере (ow:eq:on) — только у инструментов без сервера. Друг владельца
  // включил Arbitrage ещё 11.12, когда инструменты были «скоро» и жили только в приложении; плитка
  // так и горела, а слежки на сервере не было — человек думал, что Arbitrage работает
  const localOn = [...on].filter(id => !TOOL_INFO[id]?.server && !TOOL_INFO[id]?.search)
  const onAll = new Set([...localOn, ...(watchItems || []).filter(w => w.active).map(w => w.tool || 'sniper')])
  // ещё ничего нет (ни слежек, ни включённых инструментов) — пустой экран с подсказкой (EmptyConsole)
  const empty = watchItems !== null && watchItems.length === 0 && localOn.length === 0

  function setTool(id, value) {
    setOn(prev => {
      const next = new Set(prev)
      if (value) next.add(id)
      else next.delete(id)
      save(STORE, [...next])
      return next
    })
  }

  function openPicker(id = null) {
    setSelected(id)
    setPicking(true)
  }

  // editing — слежка, которую правят (EDIT в карточке инструмента, 14.12): сохраняем в неё же
  async function deploy(id, values, editing = null) {
    const next = { ...cfg, [id]: values }
    setCfg(next)
    save(CFG, next)
    if (TOOL_INFO[id].server) {
      // настоящая слежка на сервере; ошибку покажет шторка (ToolConfig)
      const w = {
        tool: id, collection: values.collection, markets: values.markets || MARKETS,
        backdrops: values.backdrops || [], models: values.models || [], params: values,
      }
      await (editing ? updateWatch(editing.id, w) : createWatch(w))
      await reloadWatches()
    } else {
      setTool(id, true)
    }
    setConfiguring(null)
    setPicking(false)
    const t = TOOLS.find(x => x.id === id)
    setToast(editing ? `${t.name} updated` : `${t.name} is on`)
    setTimeout(() => setToast(''), 2600)
  }

  // в Portfolio и обратно (10.12): пришли оттуда — просто возвращаемся, чтобы «Назад» не ходил по кругу.
  // 11.12: на плашке — отпечаток с главной (поменьше и тоньше), Portfolio раскрывается кругом из него
  const fpRef = useRef(null)
  function openPortfolio() {
    if (location.state?.from === 'hq') return goBack()
    const r = fpRef.current?.getBoundingClientRect()
    const origin = r ? { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) } : undefined
    navigate('/hq', { state: { origin, from: 'equipment' } })
  }

  function closeNumbers() {
    setNumbersOpen(false)
    if (location.state?.sniper) navigate('.', { replace: true, state: null })      // вернёмся сюда позже — сам не откроется
  }

  function goBack() {
    setExiting(true)
    setTimeout(() => navigate(-1), 300)
  }
  useBackButton(goBack, SCREEN)

  return (
    // страница прибита к экрану (fixed, 12.12): раньше была 100svh, и в Telegram на iPhone листался
    // весь документ — стрелка «назад» уезжала вместе со списком. Теперь листается только список
    <div className={exiting ? 'page-exit' : 'page-enter'} style={{
      position: 'fixed', inset: 0, background: '#0a0703',
      overflow: 'hidden', display: 'flex', flexDirection: 'column',
    }}>
      <Backdrop />
      <TopBar onBack={goBack} />

      <div style={{
        position: 'relative', zIndex: 10, flex: 1, overflowY: 'auto', overscrollBehavior: 'contain',
        padding: '8px 20px calc(28px + env(safe-area-inset-bottom))',
        display: 'flex', flexDirection: 'column', gap: 18,
      }}>
        <Intro />

        {empty ? <EmptyConsole onPick={() => openPicker()} /> : (
          <AddTool max={watchMax} onClick={() => openPicker()} />
        )}

        {/* 25.12 (решение владельца): Bot Buy, Number Sniper и Portfolio — кнопками в один ряд, Portfolio справа.
            Первых двух у человека нет — Portfolio прежней строкой во всю ширину. Ещё грузятся — место занято заранее,
            чтобы ряд не прыгал */}
        {strike !== null || numbers !== null ? (
          <div className="eq-row">
            {strike === undefined && <span className="eq-q eq-q-wait" aria-hidden="true" />}
            {strike && <StrikeEntry data={strike} open={strikeOpen} onOpen={() => setStrikeOpen(true)} />}
            {numbers === undefined && <span className="eq-q eq-q-wait" aria-hidden="true" />}
            {numbers && <NumberSniperEntry data={numbers} onOpen={() => setNumbersOpen(true)} />}
            <button onClick={openPortfolio} className="eq-q eq-q-pf">
              <span className="eq-scan" ref={fpRef}><Fingerprint /></span>
              <b>PORTFOLIO</b>
              <small>Your gifts</small>
            </button>
          </div>
        ) : (
          <button onClick={openPortfolio} className="eq-pf">
            <span className="eq-pf-fp" ref={fpRef}><Fingerprint /></span>
            <b style={{ flex: 1, fontSize: 14, color: '#fff', textAlign: 'left' }}>Check your Portfolio</b>
            <span style={{ font: `700 11px ${MONO}`, letterSpacing: '0.12em', color: '#a78bfa' }}>OPEN ›</span>
          </button>
        )}

        {/* слежки «Следить» — настоящие, с сервера (Watches.jsx) */}
        {!empty && <Watches items={watchItems} setItems={setWatchItems} max={watchMax} />}

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)' }}>TOOLS</span>
          <span style={{ font: `700 11px ${MONO}`, color: '#7c8593' }}>{TOOLS.filter(t => onAll.has(t.id)).length} / {TOOLS.length}</span>
        </div>
        {/* инструменты — квадратами со значками, как слоты в Portfolio (11.12). Тап — его карточка
            (ToolPicker). Все цветные и одинаковые; ярче — только выбранный после «+» (12.12) */}
        {/* пока открыт выбор, эти квадраты прячем: светятся их копии поверх затемнения */}
        <div className="eq-tiles" style={{ visibility: picking ? 'hidden' : 'visible' }}>
          {TOOLS.map((t, i) => (
            <ToolTile key={t.id} t={t} i={i} start={empty && t.id === 'sniper'} onClick={() => openPicker(t.id)} />
          ))}
        </div>
        {empty && (
          <span style={{ fontSize: 12, lineHeight: 1.45, color: 'rgba(255,255,255,0.45)', textAlign: 'center' }}>
            New here? Start with <b style={{ color: '#34e07a' }}>Search Alert</b> — it watches the search you already use.
          </span>
        )}

        {/* последние срабатывания — в самом низу (12.12) */}
        <RecentHits />
      </div>
      {picking && (
        <ToolPicker tools={TOOLS} on={onAll} selected={selected} onSelect={id => { setSelected(id); if (id) trackVisit('tool', id) }} watches={watchItems || []}
          onClose={() => setPicking(false)} onConfigure={(id, w = null) => setConfiguring({ id, watch: w })}
          onTurnOff={async id => {
            if (TOOL_INFO[id].server) {
              try { await setToolActive(id, false) } catch { notify(FAILED); return }   // не выключился — так и скажем
              await reloadWatches()
            }
            setTool(id, false)
            setPicking(false)
          }} />
      )}
      {configuring && (
        <ToolConfig t={TOOLS.find(x => x.id === configuring.id)} saved={cfg[configuring.id]} editing={configuring.watch}
          onClose={() => setConfiguring(null)} onDeploy={values => deploy(configuring.id, values, configuring.watch)}
          onDelete={async () => {
            try { await deleteWatch(configuring.watch.id) } catch { notify(FAILED); return }
            await reloadWatches()
            setConfiguring(null)
          }} />
      )}
      {toast && <div className="eq-toast" role="status">{toast}</div>}
      {numbersOpen && numbers && (
        <Suspense fallback={null}>
          <NumberSniperScreen initial={numbers} onData={setNumbers} onClose={closeNumbers} />
        </Suspense>
      )}
      {strikeOpen && (
        <Suspense fallback={null}>
          <StrikeScreen onClose={() => { setStrikeOpen(false); loadStrike().catch(() => {}) }} />
        </Suspense>
      )}
    </div>
  )
}
