import Radar from './Radar'
import ShimmerTitle from './ShimmerTitle'

/* Верх главной: радар, название, значок LIVE. size — размеры под высоту экрана (home/index.jsx). */
export default function Hero({ size }) {
  return (
    <div style={{ padding: `${size.heroTop}px 24px 0`, display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative', zIndex: 1 }}>

      {/* радар рисуется в 180px; на невысоком экране — уменьшенная копия */}
      <div style={{ width: 180 * size.radar, height: 160 * size.radar }}>
        <div style={{ transform: `scale(${size.radar})`, transformOrigin: 'top left' }}><Radar/></div>
      </div>

      <ShimmerTitle style={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.6px', margin: 0, lineHeight: 1 }}>
        Overwatch
      </ShimmerTitle>
      <p style={{ fontSize: 11, color: '#3f3f46', marginTop: 8, letterSpacing: '0.14em', fontWeight: 500 }}>
        TELEGRAM GIFT LISTINGS
      </p>

      {/* live badge */}
      <div style={{
        marginTop: size.live, display: 'flex', alignItems: 'center', gap: 6,
        background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)',
        borderRadius: 100, padding: '5px 12px',
      }}>
        <div style={{ width: 6, height: 6, borderRadius: '50%', background: '#4ade80', boxShadow: '0 0 6px #4ade80' }}/>
        <span style={{ fontSize: 11, color: '#52525b', letterSpacing: '0.05em' }}>LIVE</span>
      </div>
    </div>
  )
}
