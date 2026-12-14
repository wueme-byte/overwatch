// Красные уголки на захваченной карточке (TARGET) и метка сверху (14.12.2026)
export default function TargetCorners({ fresh }) {
  return (
    <div className={`tg-lock${fresh ? ' fresh' : ''}`} aria-hidden="true">
      <i className="tg-c a" /><i className="tg-c b" /><i className="tg-c c" /><i className="tg-c d" />
      <span className="tg-tag">◎ TARGET</span>
    </div>
  )
}
