import QuietHours from './QuietHours'
import { loginOf } from '../../lib/login'

/* Неподвижные части экрана Equipment: фон, полоса со стрелкой, заголовок и кнопка «+». */
const AMBER = '#ffb547'
const MONO = "'JetBrains Mono', ui-monospace, monospace"

export function Backdrop() {
  return (
    <>
      <div style={{
        position: 'absolute', top: '-20%', left: '-25%', width: 480, height: 480, borderRadius: '50%',
        background: 'radial-gradient(circle, rgba(200,120,20,0.22) 0%, transparent 65%)', filter: 'blur(60px)',
        pointerEvents: 'none',
      }} />
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        background: 'repeating-linear-gradient(0deg, rgba(255,255,255,0.018) 0 1px, transparent 1px 3px)',
      }} />
    </>
  )
}

// 13.12: полоса со стрелкой — список листается ПОД ней, а не над стрелкой и под кнопками
// Telegram (стрелка казалась съехавшей в середину списка)
export function TopBar({ onBack }) {
  return (
    <div style={{
      position: 'relative', zIndex: 30, flex: 'none', height: 'calc(var(--tg-top) + 56px)',
      background: 'linear-gradient(180deg, #0a0703 70%, rgba(10,7,3,0.85))',
      borderBottom: '1px solid rgba(255,181,71,0.08)',
    }}>
      <button
        onClick={onBack}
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
  )
}

export function Intro() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: AMBER }}>{loginOf()}://EQUIPMENT</span>
      <h1 style={{ margin: 0, fontSize: 28, fontWeight: 800, color: '#fff', letterSpacing: '-0.5px' }}>Equipment</h1>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: 'rgba(255,255,255,0.55)' }}>
        Tools that watch every market around the clock and ping you in Telegram when there is a deal.
      </p>
    </div>
  )
}

// 13.12: светится и «дышит» — с этой кнопки начинают (глаза не разбегаются)
export function AddTool({ max, onClick }) {
  return (
    <button onClick={onClick} className="eq-cta" style={{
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
        <b style={{ fontSize: 15, color: '#fff' }}>Up to {max} tools at once</b>
        <span style={{ fontSize: 13, color: 'rgba(255,255,255,0.5)' }}>Pick a tool, set it up, and it works 24/7</span>
      </span>
    </button>
  )
}
