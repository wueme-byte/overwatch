import { useState } from 'react'
import ModelIcon from '../../ModelIcon'
import { modelImageUrl } from '../../../../../api/listings'
import { rarityChip } from '../../cardLook'
import { PURPLE } from './look'
import { sharpReady } from './sharpImages'

// Крупная модель в карточке сверху. Чёткие картинки 256 px радар подгружает заранее
// (sharpImages.js, как только открылся), так что обычно она сразу чёткая. Не успела — пока
// показываем кусок общей картинки и плавно проявляем чёткую поверх, без рывка.
const BIG = 104, BIG_SHORT = 52
const SHADOW = 'drop-shadow(0 6px 14px rgba(0,0,0,0.6))'

function BigModel({ collection, name, icons, size = BIG }) {
  const url = modelImageUrl(collection, name)
  const [loaded, setLoaded] = useState(null)        // url, догрузившийся уже при показе
  const ready = sharpReady.has(url) || loaded === url
  return (
    <div style={{ position: 'relative', width: size, height: size, flexShrink: 0 }}>
      {!sharpReady.has(url) && (
        <ModelIcon name={name} size={size} icons={icons} style={{ filter: SHADOW, opacity: ready ? 0 : 1, transition: 'opacity .2s ease' }} />
      )}
      <img
        key={url}
        src={url}
        alt={name}
        onLoad={() => { sharpReady.add(url); setLoaded(url) }}
        style={{ position: 'absolute', inset: 0, width: size, height: size, objectFit: 'contain', filter: SHADOW,
          opacity: ready ? 1 : 0, transition: sharpReady.has(url) && loaded !== url ? 'none' : 'opacity .2s ease' }}
      />
    </div>
  )
}

const fmtTon = v => v == null ? '—' : `${v >= 100 ? Math.round(v) : v.toFixed(2)} GRAM`

// подсказка под моделью под пальцем
function hoverHint(selected, available) {
  if (selected) return 'SELECTED · TAP TO REMOVE'
  return available ? 'TAP TO ADD' : ''
}

// модель под пальцем — крупно, чтобы рассмотреть (на круге маски мелкие)
export default function RadarModelCard({ collection, name: hv, info: hvInfo, rarity, icons, picked, available, short }) {
  const big = short ? BIG_SHORT : BIG
  return (
    <div style={{
      marginTop: short ? 8 : 12, flexShrink: 0, display: 'flex', alignItems: 'center', gap: short ? 10 : 14, padding: short ? '6px 12px' : '12px 14px',
      borderRadius: short ? 16 : 20, background: 'radial-gradient(circle at 18% 50%, rgba(139,92,246,0.28), rgba(23,18,42,0.94) 60%)',
      border: '1px solid rgba(139,92,246,0.35)', minHeight: big + (short ? 12 : 24), boxSizing: 'border-box',
    }}>
      {hv && <BigModel collection={collection} name={hv} icons={icons} size={big} />}
      <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: short ? 2 : 6 }}>
        {hv && rarity[hv] && (
          // процент — такая же выпуклая кнопочка, как на карточке лота (07.12.2026), чуть крупнее
          <span style={{ alignSelf: 'flex-start', whiteSpace: 'nowrap', ...rarityChip(rarity[hv]), fontSize: short ? 11 : 13, padding: short ? '1px 6px' : '2px 8px', borderRadius: short ? 6 : 7 }}>
            {rarity[hv]}
          </span>
        )}
        <span style={{ fontSize: short ? 16 : 20, fontWeight: 800, lineHeight: 1.15, overflow: 'hidden', textOverflow: 'ellipsis', display: '-webkit-box', WebkitLineClamp: short ? 1 : 2, WebkitBoxOrient: 'vertical', textTransform: 'capitalize' }}>{hv || '—'}</span>
        <span style={{ fontSize: short ? 12 : 13, color: 'rgba(255,255,255,0.6)' }}>
          {hvInfo?.count ? <>floor <b style={{ color: '#fff' }}>{fmtTon(hvInfo.floor)}</b> · {hvInfo.count} on sale</> : 'not on sale now'}
        </span>
        <span style={{ fontSize: short ? 10 : 11, fontWeight: 800, color: hv && picked.has(hv) ? PURPLE : 'rgba(255,255,255,0.4)' }}>
          {hv ? hoverHint(picked.has(hv), available(hv)) : ''}
        </span>
      </div>
    </div>
  )
}
