/* Лист поверх штаба: 'list' — весь список, 'info' — сводка; open: null — закрыт. */
export default function InfoSheet({ open, data, onClose, children }) {
  return (
    <div className={`hqs${open ? ' on' : ''}`} aria-hidden={!open}>
      <div className="hqs-top">
        <span className="hq-lb">{open === 'info' ? 'STATS' : `ALL GIFTS · ${data.gifts.length} NFT`}</span>
        <button className="hq-back" onClick={onClose} aria-label="Close">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
      <div className="hqs-list">{children}</div>
    </div>
  )
}
