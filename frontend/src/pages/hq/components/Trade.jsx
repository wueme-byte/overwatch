import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { saveFilters, setLast } from '../../../api/savedSearch'
import { SELL_MARKETS } from '../../../lib/sellMarkets'
import { colKey } from '../fmt'

/* BUY / SELL под кольцом (14.12.2026): появляются, когда выбран подарок (кусок кольца).
   BUY  — «найти такой же»: подтверждение и Search с этой коллекцией и моделью.
          Модель — если она у выбранных подарков одна; разные модели — вся коллекция.
   SELL — выбрать маркет: Telegram (сам подарок), Portals, MRKT (lib/sellMarkets.js). */

function modelsOf(slice, gifts) {
  const models = new Set(gifts.filter(g => colKey(g) === slice.key).map(g => g.model).filter(Boolean))
  return models.size === 1 ? [...models] : []
}

const haptic = kind => { try { window.Telegram?.WebApp?.HapticFeedback?.impactOccurred(kind) } catch { /* без вибро */ } }

export default function Trade({ slice, gifts }) {
  const navigate = useNavigate()
  const [ask, setAsk] = useState(null)          // 'buy' | 'sell'
  if (!slice?.top?.collection) return null
  const models = modelsOf(slice, gifts)
  const what = models.length ? `${slice.name} · ${models[0]}` : slice.name

  const buy = () => {
    saveFilters(slice.top.collection, models, [])
    setLast(slice.top.collection)
    navigate('/search')
  }

  return (
    <>
      <div className="hqt">
        <button className="hqt-btn buy" onClick={() => { haptic('medium'); setAsk('buy') }}>BUY</button>
        <button className="hqt-btn sell" onClick={() => { haptic('medium'); setAsk('sell') }}>SELL</button>
      </div>

      <div className={`hqt-veil${ask ? ' on' : ''}${ask === 'buy' ? ' low' : ''}`} onClick={() => setAsk(null)} aria-hidden={!ask}>
        <div className={`hqt-sheet ${ask || ''}`} onClick={e => e.stopPropagation()} role="dialog">
          {ask === 'buy' && <>
            <span className="hq-lb">BUY</span>
            <p className="hqt-q">Find <b>{what}</b> on the markets?</p>
            <div className="hqt-yn">
              <button className="hqt-btn no" onClick={() => setAsk(null)}>NO</button>
              <button className="hqt-btn buy" onClick={buy}>YES</button>
            </div>
          </>}
          {ask === 'sell' && <>
            <p className="hqt-q">{slice.count > 1 ? slice.name : `${slice.top.title} #${slice.top.number}`} — choose a market</p>
            <div className="hqt-cards">
              {SELL_MARKETS.map(m => (
                <a key={m.id} className={`hqt-card ${m.id.toLowerCase()}`} href={m.url(slice.top)} target="_blank" rel="noopener noreferrer"
                  onClick={() => setTimeout(() => setAsk(null), 300)}>
                  <i className="hqt-fx" aria-hidden="true" />
                  {m.id === 'MRKT'
                    ? <span className="hqt-badge" aria-hidden="true">MRKT</span>   /* свой значок: у картинки жёлтый квадрат */
                    : <img src={m.logo} alt="" />}
                  <span className="hqt-cap"><b>{m.name}</b><small>{m.tag}</small></span>
                </a>
              ))}
            </div>
            <button className="hqt-btn no wide" onClick={() => setAsk(null)}>CANCEL</button>
          </>}
        </div>
      </div>
    </>
  )
}
