import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { TOOLS } from './tools'
import '@fontsource/chakra-petch/latin-700.css'
// моноширинный — для подписей, консольных строк и окна удаления; раньше приходил только с Portfolio (12.12)
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import ToolPicker, { ToolTile } from './ToolPicker'
import ToolConfig from './ToolConfig'
import { TOOL_INFO } from './toolInfo'
import { MARKETS, canWatch, createWatch, deleteWatch, listWatches, setToolActive, updateWatch } from '../../api/watches'
import { Fingerprint } from '../home/components/HqEntry'
import useLockPage from '../../hooks/useLockPage'
import EmptyConsole from './EmptyConsole'
import StrikeEntry from './StrikeEntry'
import NumberSniperEntry from './NumberSniperEntry'
import RecentHits from './RecentHits'
import Watches from './Watches'
import QuietHours from './QuietHours'
import { FAILED, notify } from '../../lib/notify'
import { loadPref, savePref } from '../../lib/cloudPrefs'
import { trackVisit } from '../../api/visit'
import { strikeList } from '../../api/strike'
import { numberSniperMe } from '../../api/numberSniper'
// Strike (21.12): экран грузится отдельным куском, только когда его открыли
const StrikeScreen = lazy(() => import('./StrikeScreen'))
const NumberSniperScreen = lazy(() => import('./NumberSniperScreen'))

// Equipment — инструменты, которые следят за рынком и пишут в Telegram (задумка 10.12.2026).
// Пока ни один не работает: экран показывает, что будет, с пометкой SOON. Всё бесплатно.
// Плашки — как в макете «5 · Список»; переключатель — глаз (Eye). Какие глаза открыты, пока
// помним только в браузере (ow:eq:on): когда инструменты заработают, их можно взять как выбор человека.
// Дальше здесь: «+» → выбор инструмента → его настройки → плашка в списке (макет «Equipment»).
const AMBER = '#ffb547'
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
  // Strike — только тем, кому открыт Vault (сервер отвечает 403 остальным): null — не знаем/закрыт
  const [strike, setStrike] = useState(null)
  const [strikeOpen, setStrikeOpen] = useState(false)
  const loadStrike = () => strikeList().then(d => {
    const now = Date.now()
    setStrike({ ...d, armed: d.strikes.filter(x => x.active && x.bought < x.qty && !(x.expires && x.expires * 1000 < now)).length })
  })
  useEffect(() => { loadStrike().catch(() => setStrike(null)) }, [])
  // Number Sniper (23.12): null — закрыт для этого человека или Telegram не ответил, плашки нет
  const [numbers, setNumbers] = useState(null)
  const [numbersOpen, setNumbersOpen] = useState(false)
  useEffect(() => { numberSniperMe().then(setNumbers).catch(() => setNumbers(null)) }, [])
  // слежки с сервера (12.12): и «Your overwatches», и какие инструменты горят (Model floor,
  // Black hunter, Sniper — если у человека есть включённая слежка этого инструмента)
  const [watchItems, setWatchItems] = useState(null)
  const [watchMax, setWatchMax] = useState(5)              // мест для слежек: 5, у владельца 10 (сервер)
  const reloadWatches = () => listWatches().then(r => { setWatchItems(r.items); setWatchMax(r.max || 5) }).catch(() => setWatchItems(w => w || []))
  useEffect(() => { if (canWatch()) reloadWatches() }, [])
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

  const location = useLocation()

  // в Portfolio и обратно (10.12): пришли оттуда — просто возвращаемся, чтобы «Назад» не ходил по кругу.
  // 11.12: на плашке — отпечаток с главной (поменьше и тоньше), Portfolio раскрывается кругом из него
  const fpRef = useRef(null)
  function openPortfolio() {
    if (location.state?.from === 'hq') return goBack()
    const r = fpRef.current?.getBoundingClientRect()
    const origin = r ? { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) } : undefined
    navigate('/hq', { state: { origin, from: 'equipment' } })
  }

  function goBack() {
    setExiting(true)
    setTimeout(() => navigate(-1), 300)
  }

  return (
    // страница прибита к экрану (fixed, 12.12): раньше была 100svh, и в Telegram на iPhone листался
    // весь документ — стрелка «назад» уезжала вместе со списком. Теперь листается только список
    <div className={exiting ? 'page-exit' : 'page-enter'} style={{
      position: 'fixed', inset: 0, background: '#0a0703',
      overflow: 'hidden', display: 'flex', flexDirection: 'column',
    }}>
      <div style={{
        position: 'absolute', top: '-20%', left: '-25%', width: 480, height: 480, borderRadius: '50%',
        background: 'radial-gradient(circle, rgba(200,120,20,0.22) 0%, transparent 65%)', filter: 'blur(60px)',
        pointerEvents: 'none',
      }} />
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        background: 'repeating-linear-gradient(0deg, rgba(255,255,255,0.018) 0 1px, transparent 1px 3px)',
      }} />

      {/* 13.12: полоса со стрелкой — список листается ПОД ней, а не над стрелкой и под кнопками
          Telegram (стрелка казалась съехавшей в середину списка) */}
      <div style={{
        position: 'relative', zIndex: 30, flex: 'none', height: 'calc(var(--tg-top) + 56px)',
        background: 'linear-gradient(180deg, #0a0703 70%, rgba(10,7,3,0.85))',
        borderBottom: '1px solid rgba(255,181,71,0.08)',
      }}>
        <button
          onClick={goBack}
          className="back-btn"
          aria-label="Back"
          style={{
            // фон плотнее (12.12) — стрелка читается поверх плашек, которые проезжают под ней
            position: 'absolute', bottom: 12, left: 16,
            width: 32, height: 32, borderRadius: '50%',
            background: 'rgba(24,14,40,0.85)', border: '1px solid rgba(139,92,246,0.35)',
            color: '#a78bfa', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer',
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
            <polyline points="15 18 9 12 15 6" />
          </svg>
        </button>
        {/* тихие часы — маленький значок справа (14.12) */}
        <QuietHours />
      </div>

      <div style={{
        position: 'relative', zIndex: 10, flex: 1, overflowY: 'auto', overscrollBehavior: 'contain',
        padding: '8px 20px calc(28px + env(safe-area-inset-bottom))',
        display: 'flex', flexDirection: 'column', gap: 18,
      }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: AMBER }}>OW://EQUIPMENT</span>
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 800, color: '#fff', letterSpacing: '-0.5px' }}>Equipment</h1>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: 'rgba(255,255,255,0.55)' }}>
            Tools that watch every market around the clock and ping you in Telegram when there is a deal.
          </p>
        </div>

        {empty ? <EmptyConsole onPick={() => openPicker()} /> : (
          // 13.12: светится и «дышит» — с этой кнопки начинают (глаза не разбегаются)
          <button onClick={() => openPicker()} className="eq-cta" style={{
            borderRadius: 18, border: '1.5px solid rgba(255,181,71,0.55)', background: 'rgba(255,181,71,0.07)',
            padding: '18px 16px', display: 'flex', alignItems: 'center', gap: 14, cursor: 'pointer', textAlign: 'left',
            fontFamily: 'inherit', color: 'inherit',
          }}>
            <span aria-hidden="true" className="eq-cta-plus" style={{
              width: 48, height: 48, borderRadius: 14, flex: 'none', border: '1px solid rgba(255,181,71,0.6)',
              display: 'flex', alignItems: 'center', justifyContent: 'center', color: AMBER,
            }}>
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 5v14M5 12h14" /></svg>
            </span>
            <span style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <b style={{ fontSize: 15, color: '#fff' }}>Up to {watchMax} tools at once</b>
              <span style={{ fontSize: 13, color: 'rgba(255,255,255,0.5)' }}>Pick a tool, set it up, and it works 24/7</span>
            </span>
          </button>
        )}

        {/* Strike — автовыкуп с баланса Vault (21.12): главный инструмент, крупнее остальных */}
        {strike && <StrikeEntry armed={strike.armed} onOpen={() => setStrikeOpen(true)} />}
        {numbers && <NumberSniperEntry data={numbers} onOpen={() => setNumbersOpen(true)} />}

        {/* в Portfolio: фирменный фиолетовый, слева отпечаток как на главной */}
        <button onClick={openPortfolio} className="eq-pf">
          <span className="eq-pf-fp" ref={fpRef}><Fingerprint /></span>
          <b style={{ flex: 1, fontSize: 14, color: '#fff', textAlign: 'left' }}>Check your Portfolio</b>
          <span style={{ font: `700 11px ${MONO}`, letterSpacing: '0.12em', color: '#a78bfa' }}>OPEN ›</span>
        </button>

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
      {numbersOpen && (
        <Suspense fallback={null}>
          <NumberSniperScreen initial={numbers} onData={setNumbers} onClose={() => setNumbersOpen(false)} />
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
