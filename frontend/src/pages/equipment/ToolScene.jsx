// Картинка-сценка в карточке инструмента (21.12.2026, макет «Инструменты: проще»): вместо трёх
// шагов человек видит, что поймает инструмент — например, три подарка одной модели, и один
// со скидкой подсвечен. Подарки — три картинки из public/tools; цифры — для примера.

const IMG = name => `${import.meta.env.BASE_URL}tools/${name}.jpg`
const HORSE = IMG('horse'), CAP = IMG('cap'), CREAM = IMG('cream')

function Lot({ img, price, hot, tag, sub, dark, w = 76 }) {
  return (
    <span className={`eq-lot${hot ? ' hot' : ''}${dark ? ' dark' : ''}`} style={{ width: w }}>
      {tag && <em>{tag}</em>}
      <img src={img} alt="" width={w - 12} height={w - 12} decoding="async" />
      <b>{price}</b>
      {sub && <small>{sub}</small>}
    </span>
  )
}

const Arrow = ({ label }) => (
  <span className="eq-scene-arrow">
    {label && <b>{label}</b>}
    <svg width="30" height="14" viewBox="0 0 30 14" aria-hidden="true"><path d="M1 7h26M21 1l6 6-6 6" /></svg>
  </span>
)

const SCENES = {
  sniper: () => (
    <>
      <span className="eq-scene-filters"><i>Durov’s Cap</i><i>Pink</i><i>≤ 120 GRAM</i></span>
      <Arrow />
      <Lot img={CAP} price="112" hot tag="✓" w={86} />
    </>
  ),
  target: () => (
    <>
      <span className="eq-scene-aim">
        <img src={HORSE} alt="" width="70" height="70" decoding="async" />
        <svg width="94" height="94" viewBox="0 0 94 94" aria-hidden="true">
          <circle cx="47" cy="47" r="43" strokeDasharray="6 6" />
          <path d="M47 0v10M47 84v10M0 47h10M84 47h10" />
        </svg>
      </span>
      <span className="eq-scene-events">
        <b>▼ −9%</b><i>▲ +5%</i><i>→ MRKT</i><i>✓ SOLD</i><i>↺ BACK</i>
      </span>
    </>
  ),
  model: () => (
    <>
      <Lot img={HORSE} price="14.6" />
      <Lot img={HORSE} price="14.9" />
      <Lot img={HORSE} price="11.6" hot tag="−20%" />
    </>
  ),
  arb: () => (
    <>
      <Lot img={CREAM} price="9.20" hot sub="MRKT" w={84} />
      <Arrow label="+11%" />
      <Lot img={CREAM} price="10.40" sub="PORTALS" w={84} />
    </>
  ),
  rares: () => (
    <>
      <Lot img={HORSE} price="42" />
      <Lot img={HORSE} price="48" hot tag="0.5%" sub={<s>100</s>} w={92} />
    </>
  ),
  black: () => (
    <>
      <Lot img={CREAM} price="33.1" dark />
      <Lot img={CREAM} price="34.0" dark />
      <Lot img={CREAM} price="28.0" dark hot tag="−15%" />
    </>
  ),
  dip: () => (
    <svg className="eq-scene-chart" width="280" height="126" viewBox="0 0 280 126" role="img" aria-label="7.90 → 6.95">
      <path className="area" d="M6 30 L58 28 L106 34 L146 30 L184 52 L224 76 L274 88 L274 104 L6 104Z" />
      <path className="line" d="M6 30 L58 28 L106 34 L146 30 L184 52 L224 76 L274 88" />
      <circle cx="146" cy="30" r="4" fill="#fff" />
      <circle className="dot" cx="274" cy="88" r="5" />
      <text x="146" y="18" textAnchor="middle" fill="#fff">7.90</text>
      <text className="hot" x="278" y="122" textAnchor="end">6.95 −12%</text>
    </svg>
  ),
  numbers: () => (
    <>
      <Lot img={CAP} price="#48213" />
      <Lot img={CAP} price="#777" hot tag="240" w={88} />
      <Lot img={CAP} price="#5190" />
    </>
  ),
}

export default function ToolScene({ id, caption, rtl }) {
  const Scene = SCENES[id]
  if (!Scene) return null
  return (
    <div className="eq-scene">
      {/* сценка всегда слева направо — стрелки и цены читаются одинаково на любом языке */}
      <div className="eq-scene-art" dir="ltr"><Scene /></div>
      <span dir={rtl ? 'rtl' : 'ltr'}>{caption}</span>
    </div>
  )
}
