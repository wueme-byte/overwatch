import './EquipmentVisual.css'
import { TOOLS } from '../../equipment/tools'
import { loginOf } from '../../../lib/login'

// Картинка карточки Equipment (главная): консоль с логом и стойка на 10 слотов.
// Цвета и метки — те же, что у инструментов на экране Equipment (pages/equipment/tools.js).
const tool = id => TOOLS.find(t => t.id === id)

// строки лога: [инструмент или null, текст, итог]
const LOG = [
  [null, 'scan', '5 markets', 'ok'],
  ['sniper', 'src', 'pink crush', '▸ HIT'],
  ['arb', 'arb', 'toy bears +11%', '▸ HIT'],
  ['black', 'blk', 'onyx pepe', '▸ HIT'],
  [null, 'scan', '125 col · 30s', 'ok'],
  ['sniper', 'src', 'myth mask 9.80', '▸ HIT'],
  ['model', 'mdl', 'night owl −8%', '▸ HIT'],
  ['arb', 'arb', 'vice cream +8%', '▸ HIT'],
]

// какие слоты стойки «в работе» (для картинки; это не данные пользователя)
const ON = { 0: 'sniper', 2: 'arb', 3: 'black', 6: 'model' }

export default function EquipmentVisual() {
  return (
    <div className="eqv" aria-hidden="true">
      <div className="eqv-glow" />
      <div className="eqv-lines" />
      <div className="eqv-scan" />
      <div className="eqv-panes">
        <div className="eqv-pane eqv-term">
          <div className="eqv-hd">{loginOf()}://CONSOLE</div>
          <div className="eqv-win">
            <div className="eqv-log">
              {LOG.map(([id, tag, text, result], i) => {
                const c = id ? tool(id).color : null
                return (
                  <div key={i} className="eqv-ln" style={{ animationDelay: `${i * 0.4}s` }}>
                    <span className={c ? undefined : 'eqv-dim'} style={c ? { color: c } : undefined}>[{tag}]</span>
                    {' '}{text}{' '}
                    <b className={c ? undefined : 'eqv-dim'} style={c ? { color: c } : undefined}>{result}</b>
                  </div>
                )
              })}
              <div><span style={{ color: '#ffb547' }}>$</span> <span className="eqv-cur" /></div>
            </div>
          </div>
        </div>
        <div className="eqv-pane eqv-rack">
          <div className="eqv-hd"><span>RACK</span><span>4/10</span></div>
          <div className="eqv-slots">
            {Array.from({ length: 10 }, (_, i) => {
              const t = ON[i] && tool(ON[i])
              return (
                <div key={i} className={`eqv-slot${t ? ' on' : ''}`}
                  style={t ? { '--c': t.color, '--t': `${0.7 + i * 0.27}s` } : undefined}>
                  <i className="eqv-led" />
                  <span className="eqv-bar"><i style={{ '--c': TOOLS[i % TOOLS.length].color, '--i': i }} /></span>
                  <span className="eqv-id">{t ? t.short : String(i + 1).padStart(2, '0')}</span>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
