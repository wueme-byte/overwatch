/* Фон главной: два мягких пятна света и сетка точек. */
export default function Backdrop() {
  return (
    <>
      {/* ── ambient orbs ── */}
      <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden' }}>
        <div className="orb-a" style={{
          position: 'absolute', top: '-10%', left: '-10%',
          width: 320, height: 320, borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(109,40,217,0.18) 0%, transparent 70%)',
        }}/>
        <div className="orb-b" style={{
          position: 'absolute', bottom: '5%', right: '-15%',
          width: 280, height: 280, borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(3,105,161,0.14) 0%, transparent 70%)',
        }}/>
      </div>

      {/* ── dot grid ── */}
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        backgroundImage: 'radial-gradient(rgba(255,255,255,0.025) 1px, transparent 1px)',
        backgroundSize: '20px 20px',
      }}/>
    </>
  )
}
