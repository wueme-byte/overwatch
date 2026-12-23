// Плашка автовыкупа на экране Equipment (21.12.2026). С 23.12 для людей он AUTOBUY, в коде — прежний Strike. Остальные инструменты пишут, а этот покупает сам —
// поэтому он крупнее всех: подарок в луче молнии справа, имя и состояние слева.
// Стили — в equipment.css (.eq-strike), НЕ в strike.css: тот грузится только вместе с экраном Strike,
// и до первого открытия плашка была без стилей.
const HORSE = `${import.meta.env.BASE_URL}tools/horse.jpg`

export default function StrikeEntry({ armed, onOpen }) {
  return (
    <button className={`eq-strike${armed ? ' armed' : ''}`} onClick={onOpen}>
      <span className="eq-strike-in">
        <span className="eq-strike-art" aria-hidden="true">
          <img src={HORSE} alt="" width="112" height="112" decoding="async" />
          <svg viewBox="0 0 150 150" fill="none">
            <path className="glow" d="M112 -6L66 66h30L58 156" />
            <path className="bolt" d="M118 -8L58 72h31L50 158l66-98H84z" />
          </svg>
        </span>
        <span className="eq-strike-txt">
          <span className="eq-strike-st"><i />{armed ? `${armed} ARMED` : 'NOTHING ARMED'}</span>
          <b>AUTOBUY</b>
          <span className="eq-strike-sub">Set your price.<br />It buys for you.</span>
          <span className="eq-strike-go">{armed ? 'Open' : 'Set up'} ›</span>
        </span>
      </span>
    </button>
  )
}
