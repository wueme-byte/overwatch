// Экран «идут технические работы» (11.12.2026): его видят все, кроме владельца, пока на
// сервере включён MAINTENANCE (routes/access.py). Стиль — как у DesktopBlock.
export default function Maintenance() {
  return (
    <div style={{
      background: '#080808', height: '100svh', display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center', position: 'relative', overflow: 'hidden', padding: 24,
      boxSizing: 'border-box', fontFamily: 'Manrope, system-ui, sans-serif',
    }}>
      <div style={{
        position: 'absolute', top: '-15%', left: '-20%', width: 460, height: 460, borderRadius: '50%',
        background: 'radial-gradient(circle, rgba(109,40,217,0.18) 0%, transparent 70%)', pointerEvents: 'none',
      }} />
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        backgroundImage: 'radial-gradient(rgba(255,255,255,0.025) 1px, transparent 1px)', backgroundSize: '24px 24px',
      }} />
      <div style={{ position: 'relative', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
        <svg width="56" height="56" viewBox="0 0 48 48" fill="none" aria-hidden="true" style={{ opacity: 0.8 }}>
          <circle cx="24" cy="24" r="22" stroke="rgba(139,92,246,0.45)" strokeWidth="1" />
          <circle cx="24" cy="24" r="14" stroke="rgba(139,92,246,0.35)" strokeWidth="1" />
          <circle cx="24" cy="24" r="6" stroke="rgba(139,92,246,0.5)" strokeWidth="1" />
          <path d="M24 24 L24 2" stroke="#a78bfa" strokeWidth="1.5" strokeLinecap="round">
            <animateTransform attributeName="transform" type="rotate" from="0 24 24" to="360 24 24" dur="4s" repeatCount="indefinite" />
          </path>
        </svg>
        <span style={{ font: "700 10px 'JetBrains Mono', ui-monospace, monospace", letterSpacing: '0.18em', color: '#a78bfa' }}>OVERWATCH</span>
        <h1 style={{ margin: 0, fontSize: 24, fontWeight: 800, color: '#fff', letterSpacing: '-0.3px' }}>Technical works in progress</h1>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: 'rgba(255,255,255,0.6)', maxWidth: 300 }}>
          Идут технические работы.<br />We’re upgrading Overwatch — back soon.
        </p>
      </div>
    </div>
  )
}
