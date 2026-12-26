// «С чем сравнивать цену» в Under model (27.12.2026): такая же модель или такой же фон
const ICONS = {
  model: (
    <svg width="26" height="26" viewBox="0 0 26 26" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 11h18v11H4zM3 7h20v4H3zM13 7v15M13 7C9 7 7 5 8.5 3.5S13 4 13 7c0-3 3-5 4.5-3.5S17 7 13 7" />
    </svg>
  ),
  backdrop: (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <rect x="2" y="2" width="22" height="22" rx="6" fill="#558cc4" />
      <path d="M2 18L18 2h2a4 4 0 014 4v14a4 4 0 01-4 4H6a4 4 0 01-4-4z" fill="#a677d5" />
    </svg>
  ),
}

export default function CompareBy({ options, labels, value, onChange }) {
  return (
    <div className="eq-seg">
      {options.map(o => (
        <button key={o} onClick={() => onChange(o)} aria-pressed={value === o}>{ICONS[o]}{labels[o]}</button>
      ))}
    </div>
  )
}
