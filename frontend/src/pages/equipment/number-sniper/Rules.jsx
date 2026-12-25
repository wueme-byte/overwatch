import { Padlock } from './parts'

// Пять правил: один раз перед первым входом, потом по кнопке How it works
const RULES = [
  [<span key="g" className="ns-p-gift"><i /><i /></span>, 'Glowing gifts are ready', 'Tap one to start. Dim gifts have to wait for Telegram.'],
  [<span key="r" className="ns-pad mini"><i className="ns-key digit">7</i><i className="ns-key digit">7</i></span>, 'Pick a number', 'Numbers go up one by one: 1, 2, 3. We wait for yours.'],
  [<span key="b" className="ns-p-bars"><i /><i /><i /><i /><i /></span>, 'Use 3 to 5 gifts', 'One aims for your number. The rest get numbers around it.'],
  [<svg key="s" width="48" height="48" viewBox="0 0 24 24" fill="#ffd25e"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4-5.7-3.1-5.7 3.1 1.2-6.4L2.8 9.5l6.4-.8z" /></svg>, 'Have Stars ready', 'Telegram takes Stars for each upgrade. You set the limit.'],
  [<span key="l" style={{ color: '#ff9d6b' }}><Padlock size={44} /></span>, 'No undo, no promise', 'An upgraded gift stays upgraded, even if we miss.'],
]

export default function Rules({ live, onDone }) {
  return (
    <>
      <h1>Five things to know</h1>
      <p className="ns-sub">{live ? 'A real hunt uses your gifts and Stars. Practice is free.' : 'For now this is practice: real numbers, nothing is spent.'}</p>
      <div className="ns-rules">
        {RULES.map(([pic, title, text]) => (
          <div key={title}><span className="ns-pic" aria-hidden="true">{pic}</span><span><b>{title}</b><small>{text}</small></span></div>
        ))}
      </div>
      <button className="ns-cta" onClick={onDone}>Got it, show my gifts</button>
    </>
  )
}
