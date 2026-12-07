// Название «Overwatch» с бегущим фиолетовым бликом.
// Текст рисуется один раз; блик — копия текста другого цвета в «окне»: окно едет
// вправо, а копия внутри — влево ровно настолько же, поэтому буквы стоят на месте,
// а по ним проходит полоса. Всё двигает видеокарта (только transform).
// (07.12.2026: раньше блик бежал через background-position — текст перерисовывался
// 60 раз в секунду, это последнее, что грело телефон на главной.)

// окно блика — доля ширины названия; края растворяются, середина самая яркая
const W = 0.7
const CSS = `
@keyframes ow-shine-win { from { transform: translateX(-100%); } to { transform: translateX(${100 / W}%); } }
@keyframes ow-shine-txt { from { transform: translateX(${W * 100}%); } to { transform: translateX(-100%); } }
@media (prefers-reduced-motion: reduce) { .ow-shine { animation: none !important; opacity: 0; } }
`
const RUN = '2.6s linear 1.3s infinite'
const WINDOW_MASK = 'linear-gradient(90deg, transparent, #000 50%, transparent)'

export default function ShimmerTitle({ children, style }) {
  const text = {
    background: 'linear-gradient(90deg, #e4e4e7 0%, #fff 50%, #e4e4e7 100%)',
    WebkitBackgroundClip: 'text', backgroundClip: 'text', WebkitTextFillColor: 'transparent',
  }
  return (
    <h1 style={{ ...style, position: 'relative' }}>
      <style>{CSS}</style>
      <span style={text}>{children}</span>
      <span aria-hidden className="ow-shine" style={{
        position: 'absolute', top: 0, bottom: 0, left: 0, width: `${W * 100}%`, overflow: 'hidden',
        WebkitMaskImage: WINDOW_MASK, maskImage: WINDOW_MASK, animation: `ow-shine-win ${RUN}`,
        pointerEvents: 'none',
      }}>
        <span className="ow-shine" style={{
          position: 'absolute', top: 0, left: 0, width: `${100 / W}%`, whiteSpace: 'nowrap',
          color: '#b9a3fb', animation: `ow-shine-txt ${RUN}`,
        }}>{children}</span>
      </span>
    </h1>
  )
}
