// Пустой Equipment (12.12.2026, макет «Пусто · вариант 1: три шага», выбран пользователем):
// пока нет ни одной слежки и ни одного включённого инструмента — вместо «Up to 10 tools» и
// пустого списка слежек одна карточка: что здесь будет, три шага и кнопка выбрать инструмент.

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const AMBER = '#ffb547'
const STEPS = ['Pick a tool below', 'Choose a collection and your terms', 'Get a ping in Telegram when it hits']

export default function EmptyConsole({ onPick }) {
  return (
    <div style={{
      borderRadius: 20, border: '1px solid rgba(255,181,71,.28)', padding: '20px 18px 18px',
      background: 'linear-gradient(160deg, rgba(255,181,71,.09), rgba(255,181,71,.02))',
      display: 'flex', flexDirection: 'column', gap: 16,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
        <svg className="eq-quiet" width="56" height="56" viewBox="0 0 56 56" aria-hidden="true" style={{ flex: 'none' }}>
          <circle cx="28" cy="28" r="26" fill="none" stroke={AMBER} strokeOpacity=".25" />
          <circle cx="28" cy="28" r="17" fill="none" stroke={AMBER} strokeOpacity=".4" />
          <circle cx="28" cy="28" r="8" fill="none" stroke={AMBER} strokeOpacity=".6" />
          <path className="eq-quiet-beam" d="M28 28L48 14" stroke={AMBER} strokeWidth="2" strokeLinecap="round" />
          <circle cx="28" cy="28" r="3" fill={AMBER} />
        </svg>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <b style={{ fontSize: 18, fontWeight: 800, color: '#fff' }}>Your console is quiet</b>
          <span style={{ fontSize: 13, lineHeight: 1.45, color: 'rgba(255,255,255,.6)' }}>
            Deploy a tool and it watches the markets for you — even when the app is closed.
          </span>
        </div>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
        {STEPS.map((s, i) => (
          <span key={s} style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 13, color: 'rgba(255,255,255,.8)' }}>
            <b style={{
              flex: 'none', width: 20, height: 20, borderRadius: 6, display: 'grid', placeItems: 'center',
              font: `700 10px ${MONO}`, color: AMBER, background: 'rgba(255,181,71,.14)',
            }}>{i + 1}</b>{s}
          </span>
        ))}
      </div>
      <button onClick={onPick} style={{
        height: 48, borderRadius: 14, border: 0, cursor: 'pointer', background: AMBER, color: '#1a1006',
        fontFamily: 'inherit', fontWeight: 800, fontSize: 15,
      }}>Pick your first tool</button>
    </div>
  )
}
