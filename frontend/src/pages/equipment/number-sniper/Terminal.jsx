import '@fontsource/vt323/latin-400.css'
import './terminal.css'
import { loginOf } from '../../../lib/login'
import { speedOf } from './craftLines'

// Терминал как на старой Unix-машине: зелёный люминофор, команда сверху, журнал с [  OK  ], внизу загрузка.
// Номера, которые улучшают прямо сейчас, по строке на каждый; новые — снизу.
// Строка: { id, at, kind, n | text }. kind: craft чужой, mine наш, hit цель наша, lost цель у другого,
// note пояснение, shot выстрел, won / fail итог.
const clock = at => new Date(at).toLocaleTimeString('en-GB')
const TAIL = { craft: '  OK  ', mine: ' YOU  ', hit: ' YOURS', lost: 'TAKEN ', won: ' DONE ', fail: 'FAILED' }
const BARS = 10
const file = name => name.toLowerCase().replace(/[^a-z0-9]+/g, '_')
// 1 номер в 20 секунд — одна палочка, 20 в секунду — все десять
const loadOf = rate => (rate > 0 ? Math.max(1, Math.min(BARS, Math.round(3.5 * Math.log10(rate) + 5.4))) : 0)

export default function Terminal({ name, lines, rate, size = '', ref }) {
  const load = loadOf(rate), log = file(name)
  return (
    <div className={`tt ${size}`} ref={ref}>
      <p className="tt-cmd"><b>{loginOf()}@overwatch</b>:~# tail -f {log}</p>
      <div className="tt-out" role="log" aria-live="off">
        <div>
          {lines.map(l => (
            <p key={l.id} className={`t-${l.kind}`}>
              <time>{clock(l.at)}</time>
              <span>{l.n ? <>{log} <b data-n={l.n}>#{l.n}</b></> : <>sniper: {l.text}</>}</span>
              {TAIL[l.kind] && <em>[{TAIL[l.kind]}]</em>}
            </p>
          ))}
          <p className="t-cursor"><i /></p>
        </div>
      </div>
      {rate !== undefined && (
        <p className="tt-load" aria-label={`Load: ${speedOf(rate) || 'unknown'}`}>
          load[<span>{Array.from({ length: BARS }, (_, i) => <i key={i} className={i < load ? (i > 7 ? 'red' : i > 5 ? 'mid' : 'on') : ''}>{i < load ? '|' : '.'}</i>)}</span>]<b>{speedOf(rate) || '--'}</b>
        </p>
      )}
    </div>
  )
}
