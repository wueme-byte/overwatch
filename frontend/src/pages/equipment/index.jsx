import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { TOOLS } from './tools'
import Eye from './Eye'

// Equipment — инструменты, которые следят за рынком и пишут в Telegram (задумка 10.12.2026).
// Пока ни один не работает: экран показывает, что будет, с пометкой SOON. Всё бесплатно.
// Плашки — как в макете «5 · Список»; переключатель — глаз (Eye). Какие глаза открыты, пока
// помним только в браузере (ow:eq:on): когда инструменты заработают, их можно взять как выбор человека.
// Дальше здесь: «+» → выбор инструмента → его настройки → плашка в списке (макет «Equipment»).
const AMBER = '#ffb547'
const MONO = "'JetBrains Mono', ui-monospace, monospace"
const STORE = 'ow:eq:on'

function loadOn() {
  try { return new Set(JSON.parse(localStorage.getItem(STORE)) || []) } catch { return new Set() }
}

export default function Equipment() {
  const navigate = useNavigate()
  const [exiting, setExiting] = useState(false)
  const [on, setOn] = useState(loadOn)

  function toggle(id) {
    setOn(prev => {
      const next = new Set(prev)
      if (!next.delete(id)) next.add(id)
      try { localStorage.setItem(STORE, JSON.stringify([...next])) } catch { /* приватный режим */ }
      return next
    })
  }

  const location = useLocation()

  // в Portfolio и обратно (10.12): пришли оттуда — просто возвращаемся, чтобы «Назад» не ходил по кругу
  function openPortfolio() {
    if (location.state?.from === 'hq') return goBack()
    navigate('/hq', { state: { from: 'equipment' } })
  }

  function goBack() {
    setExiting(true)
    setTimeout(() => navigate(-1), 300)
  }

  return (
    <div className={exiting ? 'page-exit' : 'page-enter'} style={{
      position: 'relative', height: '100svh', background: '#0a0703',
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

      <button
        onClick={goBack}
        className="back-btn"
        aria-label="Back"
        style={{
          position: 'absolute', top: 'calc(16px + var(--tg-top))', left: 16, zIndex: 20,
          width: 32, height: 32, borderRadius: '50%',
          background: 'rgba(139,92,246,0.12)', border: '1px solid rgba(139,92,246,0.25)',
          color: '#a78bfa', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer',
        }}
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
          <polyline points="15 18 9 12 15 6" />
        </svg>
      </button>

      <div style={{
        position: 'relative', zIndex: 10, flex: 1, overflowY: 'auto', overscrollBehavior: 'contain',
        padding: 'calc(var(--tg-top) + 64px) 20px calc(28px + env(safe-area-inset-bottom))',
        display: 'flex', flexDirection: 'column', gap: 18,
      }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: AMBER }}>OW://EQUIPMENT</span>
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 800, color: '#fff', letterSpacing: '-0.5px' }}>Equipment</h1>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: 'rgba(255,255,255,0.55)' }}>
            Tools that watch every market around the clock and ping you in Telegram the moment there is a deal.
          </p>
          <span style={{
            alignSelf: 'flex-start', marginTop: 4, padding: '5px 10px', borderRadius: 999,
            background: 'rgba(255,181,71,0.1)', border: '1px solid rgba(255,181,71,0.35)',
            font: `700 10px ${MONO}`, letterSpacing: '0.1em', color: AMBER,
          }}>COMING SOON · FREE FOR EVERYONE</span>
        </div>

        <div style={{
          borderRadius: 18, border: '1.5px dashed rgba(255,181,71,0.4)', background: 'rgba(255,181,71,0.04)',
          padding: '18px 16px', display: 'flex', alignItems: 'center', gap: 14,
        }}>
          <span aria-hidden="true" style={{
            width: 48, height: 48, borderRadius: 14, flex: 'none', border: '1px solid rgba(255,181,71,0.35)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', color: AMBER,
          }}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 5v14M5 12h14" /></svg>
          </span>
          <span style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            <b style={{ fontSize: 15, color: '#fff' }}>Up to 10 tools at once</b>
            <span style={{ fontSize: 13, color: 'rgba(255,255,255,0.5)' }}>Pick a tool, set it up, and it works 24/7</span>
          </span>
        </div>

        <button onClick={openPortfolio} style={{
          borderRadius: 16, border: '1px solid rgba(52,224,122,0.3)', background: 'rgba(52,224,122,0.06)',
          padding: '12px 14px', display: 'flex', alignItems: 'center', gap: 12, cursor: 'pointer', textAlign: 'left',
        }}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#34e07a" strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="9" /><path d="M12 3v9l6.4 6.4" />
          </svg>
          <span style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <b style={{ fontSize: 14, color: '#fff' }}>Your Portfolio</b>
            <span style={{ fontSize: 12, color: 'rgba(255,255,255,0.5)' }}>Tools will watch the gifts you hold</span>
          </span>
          <span style={{ font: `700 11px ${MONO}`, letterSpacing: '0.12em', color: '#34e07a' }}>OPEN ›</span>
        </button>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)' }}>YOUR TOOLS</span>
          <span style={{ font: `700 11px ${MONO}`, color: '#7c8593' }}>{on.size} / {TOOLS.length}</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {TOOLS.map(t => {
            const isOn = on.has(t.id)
            return (
              <div key={t.id} style={{
                borderRadius: 16, padding: '12px 14px', display: 'flex', alignItems: 'center', gap: 12,
                border: `1px solid ${t.color}${isOn ? '66' : '33'}`, background: `${t.color}${isOn ? '12' : '08'}`,
                transition: 'background .25s, border-color .25s',
              }}>
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke={t.color} strokeWidth="1.9"
                  strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: 'none' }}><path d={t.icon} /></svg>
                <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 3 }}>
                  <b style={{ fontSize: 14, color: '#fff' }}>{t.name}</b>
                  <span style={{
                    fontSize: 12, color: 'rgba(255,255,255,0.6)',
                    whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                  }}>{t.what}</span>
                  <span style={{
                    font: `700 10px ${MONO}`, letterSpacing: '0.06em',
                    color: isOn ? t.color : 'rgba(255,255,255,0.38)',
                  }}>{isOn ? 'SOON · WATCHES WHEN LIVE' : 'SOON · OFF'}</span>
                </span>
                <Eye on={isOn} color={t.color} onToggle={() => toggle(t.id)}
                  label={`${isOn ? 'Turn off' : 'Turn on'} ${t.name}`} />
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
