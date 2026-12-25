// Карточка лота: модель и номер, цена, бейджи, глазик.
// Вид (цвета маркетов, шрифт цены) — cardLook.js, оформление — CardDecor.jsx,
// анимации (пропажа, смена цены, блик Best Price, въезд) — useCardFx.js.
import { useEffect, useRef, useState, memo } from 'react'
import '@fontsource/jetbrains-mono/latin-700.css'
import { priceColor, popIn, DEC_STYLE } from './priceFx'
import { useCardFx } from './useCardFx'
import { starsPrice } from '../../../lib/markets'
import { MARKETS, OW_PURPLE, PRICE_FONT, BEST_PRICE_FONT, PILL, button3d, BEST_BG, tintBg, RARITY_RAISED, RARITY_PRESSED, rarityChip, NUMBER_CHIP } from './cardLook'
import { MarketPattern, MarketBadge, BestGlow } from './CardDecor'
import { backdropCss } from '../../../lib/backdropColors'
import ModelIcon from './ModelIcon'
import gramLogo from '../../../assets/markets/gram.png'
import { trackClick } from '../../../api/visit'
import TargetCorners from './target/TargetCorners'
import { DROP_CHIP_DELAY } from './fate'

// места второй строки от левого края карточки (px): редкость → глазик → капля цвета → картинка модели.
// Без модели вместо редкости «Auction live», она длиннее — глазик правее
const EYE_LEFT = 68, EYE_LEFT_NO_MODEL = 122, DROP_LEFT = 138, DROP_SIZE = 21, ICON_LEFT = 172, ICON_SIZE = 44
// вторая строка (редкость, глазик, капля) — на ROW_DOWN ниже середины карточки: вместе с названием она
// выровнена по картинке модели. Высоты строк названия — в CardTitle
const ROW_DOWN = 8
const onRow = (left, top = `calc(50% + ${ROW_DOWN}px)`) => ({ position: 'absolute', left, top, transform: 'translateY(-50%)' })
// глазик рисуется 24×24, а нажимается в зоне 36×40 (мимо него труднее промахнуться
// и случайно открыть маркет); по бокам зона не заходит на процент и цветную каплю
const EYE_SIZE = 24, EYE_HIT_X = 6, EYE_HIT_Y = 8

// memo: перерисовывается, только если поменялись её собственные данные (замер 04.12.2026:
// на слабом телефоне перерисовка всех 15 карточек на каждое изменение давала рывки).
// fate: 'burned' | 'sold' | 'gone' | 'moved' — лот пропал: играем анимацию, потом onFateDone(адрес).
// entering — карточка добралась снизу после пропажи другой.
export default memo(function ListingCard({ item, isBest, rarity, modelIcons, onRarityClick, onEye, onSales, fate, entering, onFateDone, targeted }) {
  const { hostRef, priceRef } = useCardFx({ item, isBest, fate, entering, onFateDone })
  const market = MARKETS[item.marketplace] || MARKETS.GetGems
  const bg = isBest ? BEST_BG : tintBg(market.rgb)

  return (
    <div ref={hostRef} data-addr={item.nft_address} style={{ position: 'relative', flexShrink: 0 }}>
      {/* TARGET (14.12): захваченный лот — в красных уголках */}
      {targeted && <TargetCorners fresh={targeted === 'fresh'} />}
      <a
        // ссылка приходит с маркетплейса: в href пускаем только https (защита от javascript:)
        href={/^https:\/\//i.test(item.listing_url || '') ? item.listing_url : undefined}
        // 14.12: отметка «перешёл к покупке» (api/visit.js → clicks.py); ссылка открывается как обычно
        onClick={() => trackClick(item.marketplace, item.collection_name)}
        target="_blank"
        rel="noopener noreferrer"
        style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          padding: '12px 14px 12px 16px',
          borderRadius: 16,
          background: bg,
          border: isBest
            ? '1px solid rgba(139,92,246,0.35)'
            : '1px solid rgba(255,255,255,0.07)',
          // верхняя Best Price — своя фиолетовая полоска Overwatch, какой бы ни был маркет (04.12.2026)
          borderLeft: isBest ? `3px solid ${OW_PURPLE}` : `3px solid ${market.stripe || `rgba(${market.rgb},0.85)`}`,
          boxShadow: isBest ? '-2px 0 12px -4px rgba(139,92,246,0.9)' : 'none',
          overflow: 'hidden',
          textDecoration: 'none',
          transition: 'background 150ms ease, border-color 300ms ease, box-shadow 300ms ease',
          WebkitTapHighlightColor: 'transparent',
        }}
        onTouchStart={e => e.currentTarget.style.background = isBest ? 'rgba(109,40,217,0.25)' : 'rgba(255,255,255,0.06)'}
        onTouchEnd={e => e.currentTarget.style.background = bg}
      >
        {/* у лучшей карточки свой фон, узор маркета на ней не дублируем */}
        {isBest ? <BestGlow /> : <MarketPattern pattern={market.pattern} />}
        <CardTitle item={item} rarity={rarity} onRarityClick={onRarityClick} />
        <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 5, flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {item.model && onSales && <SalesButton onOpen={() => onSales(item)} />}
            <CardPrice item={item} isBest={isBest} priceRef={priceRef} />
          </div>
          <CardBadges item={item} isBest={isBest} />
        </div>
      </a>
      <CardEye item={item} modelIcons={modelIcons} onEye={onEye} />
    </div>
  )
})

// слева: модель и номер, под ними редкость. Название коллекции не повторяем (25.12.2026): оно в шапке экрана
function CardTitle({ item, rarity, onRarityClick }) {
  const isFragment = item.marketplace === 'Fragment'
  const number = item.model && item.name.match(/#(\d+)$/)?.[1]
  return (
    // строки 20 + 4 + 24 px; сдвиг ставит середину нижней ровно на ROW_DOWN
    <div style={{ position: 'relative', flex: 1, minWidth: 0, transform: `translateY(${ROW_DOWN - 12}px)` }}>
      {/* длинное название модели обрезается, номер виден всегда; под картинку модели строка не заходит */}
      <p style={{ maxWidth: number ? ICON_LEFT - 14 : undefined, display: 'flex', alignItems: 'center', gap: 3, height: 20, fontSize: 13, fontWeight: 600, color: '#ffffff', whiteSpace: 'nowrap', marginBottom: 4 }}>
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', minWidth: 0 }}>{number ? item.model : item.name}</span>
        {number && <span>#</span>}
        {number && <span style={NUMBER_CHIP}>{number}</span>}
      </p>
      <div style={{ display: 'flex', alignItems: 'center', height: 24, fontSize: 11 }}>
        {!item.model && <span style={{ color: 'rgba(255,255,255,0.3)' }}>{isFragment ? 'Auction live' : '\u00a0'}</span>}
        {rarity && (
          // тап по редкости — шторка со всеми моделями (а не переход по ссылке карточки).
          // Выпуклая кнопочка (блик сверху, торец снизу), чтобы было видно, что она нажимается;
          // при нажатии «вдавливается». Невидимая зона вокруг — попасть пальцем легче.
          <span
            role="button"
            onClick={e => { if (onRarityClick) { e.preventDefault(); e.stopPropagation(); onRarityClick(item.model) } }}
            onPointerDown={e => Object.assign(e.currentTarget.style, RARITY_PRESSED)}
            onPointerUp={e => Object.assign(e.currentTarget.style, RARITY_RAISED)}
            onPointerLeave={e => Object.assign(e.currentTarget.style, RARITY_RAISED)}
            style={{
              position: 'relative', flexShrink: 0, margin: '-2px 0',
              ...rarityChip(rarity),
              transition: 'transform 80ms ease, box-shadow 80ms ease',
              cursor: onRarityClick ? 'pointer' : 'default',
            }}
          >
            {rarity}
            <span aria-hidden style={{ position: 'absolute', inset: '-9px -3px' }} />
          </span>
        )}
      </div>
    </div>
  )
}

// слева от цены: «за сколько такие продавались» (sales/SalesSheet.jsx, 25.12.2026). Рисунок маленький, зона нажатия больше
function SalesButton({ onOpen }) {
  return (
    <span
      role="button" aria-label="Sales history" data-no-target
      onClick={e => { e.preventDefault(); e.stopPropagation(); onOpen() }}
      style={{ position: 'relative', display: 'flex', color: 'rgba(196,181,253,0.85)', cursor: 'pointer' }}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 3v18h18" /><path d="M7 15l4-5 3 3 6-7" />
      </svg>
      <span aria-hidden style={{ position: 'absolute', inset: '-12px -8px -10px -14px' }} />
    </span>
  )
}

// справа сверху: цена
function CardPrice({ item, isBest, priceRef }) {
  // маркет Telegram: продавец выбрал звёзды (не «только TON») — показываем цену в звёздах.
  // За TON — обычная цена в TON. В списке лот всё равно стоит по своей цене в TON
  // (Telegram сам даёт её рядом со звёздами), чтобы сортировка была общей
  const stars = starsPrice(item)
  if (stars) {
    // лот маркета Telegram продаётся за звёзды — цена в звёздах вместо TON
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
        <span style={{ ...(isBest ? BEST_PRICE_FONT : PRICE_FONT), fontVariantNumeric: 'tabular-nums' }}>
          {stars.toLocaleString('en-US')}
        </span>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="#f5c451" role="img" aria-label="Stars" style={{ display: 'block', flexShrink: 0 }}>
          <title>Stars</title>
          <polygon points="12 2 15 9 22 9.5 16.5 14 18.5 21 12 17 5.5 21 7.5 14 2 9.5 9 9" />
        </svg>
      </div>
    )
  }
  const priceText = Number(item.price_ton).toFixed(2)
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
      <span style={isBest ? BEST_PRICE_FONT : PRICE_FONT}>
        {/* «финансовая» цена: целая часть крупно, копейки мельче и тише (вариант 2, 04.12.2026).
            relative — сюда кладётся слой перелистывания цифр (rollDigits) той же разметки */}
        <span ref={priceRef} style={{ position: 'relative', display: 'inline-block', lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}>
          <span>{priceText.slice(0, -3)}</span><span style={DEC_STYLE}>{priceText.slice(-3)}</span>
        </span>
      </span>
      {/* логотип GRAM вместо подписи «TON» */}
      <img src={gramLogo} alt="GRAM" title="GRAM" style={{ width: isBest ? 17 : 15, height: isBest ? 17 : 15, display: 'block', flexShrink: 0 }} />
    </div>
  )
}

// справа снизу: разница цены, Best Price, аукцион, маркет
function CardBadges({ item, isBest }) {
  const isAuction = item.marketplace === 'Fragment' && item.attributes?.fragment_status === 'On auction'
  return (
    <div style={{ display: 'flex', gap: 4 }}>
      {/* цена сменилась, пока карточка на экране: «▼ 0.45» — остаётся до конца просмотра.
          У Best Price не показываем — там и так видно, что дешевле всех */}
      {item._price && !isBest && <PriceChip change={item._price} />}
      {/* новый лот (этап 3): значок «NEW · 4s» — через сколько Overwatch его заметил */}
      {item._drop && <NewChip drop={item._drop} />}
      {isBest && (
        <span style={{
          ...PILL,
          ...button3d({ top: '#8b5cf6', bottom: '#4c1d95', edge: '#2e1065' }),
          fontSize: 9,
          fontWeight: 700,
          color: '#ede9fe',
          letterSpacing: '0.6px',
          textTransform: 'uppercase',
        }}>Best Price</span>
      )}
      {isAuction && (
        <span style={{
          ...PILL,
          ...button3d({ top: '#c084fc', bottom: '#7e22ce', edge: '#4a1477' }),
          fontWeight: 600,
          color: '#ffffff',
        }}>Auction</span>
      )}
      <MarketBadge name={item.marketplace} />
    </div>
  )
}

// плашка «▼ 0.45»: на сколько сменилась цена, выскакивает щелчком.
// 14.12.2026: через CHIP_MS после смены плавно гаснет и убирается — на экране видны только свежие
// изменения. Новая смена цены (change.key) зажигает её снова.
const CHIP_MS = 3 * 60_000
const CHIP_FADE_MS = 1500

function PriceChip({ change }) {
  const color = priceColor(change.dir)
  const ref = useRef(null)
  // on → fading → off; состояние помнит, к какой смене цены относится: новая смена — снова 'on'
  const [fade, setFade] = useState({ key: null, phase: 'on' })
  const phase = fade.key === change.key ? fade.phase : 'on'
  useEffect(() => {
    popIn(ref.current)
    const left = Math.max(0, (change.at || Date.now()) + CHIP_MS - Date.now())
    const t1 = setTimeout(() => setFade({ key: change.key, phase: 'fading' }), left)
    const t2 = setTimeout(() => setFade({ key: change.key, phase: 'off' }), left + CHIP_FADE_MS)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [change.key, change.at])
  if (phase === 'off') return null
  return (
    <span ref={ref} style={{
      ...PILL, gap: 3, fontWeight: 800, color, background: `${color}22`,
      fontVariantNumeric: 'tabular-nums',
      opacity: phase === 'fading' ? 0 : 1, transition: `opacity ${CHIP_FADE_MS}ms ease`,
    }}>
      <svg width="8" height="8" viewBox="0 0 12 12" aria-hidden="true">
        <path d={change.dir === 'down' ? 'M6 11 L11 3 H1 Z' : 'M6 1 L11 9 H1 Z'} fill={color} />
      </svg>
      {change.diff}
    </span>
  )
}

// значок NEW: появляется, когда штамп NEW LOT улетел в угол (fate.playDrop), и через NEW_CHIP_MS
// гаснет (15.12: решение владельца — 7 с, «новый» должен быть видно новым, а не висеть минутами)
const NEW_CHIP_MS = 7000
const NEW_CHIP_FADE_MS = 600
function NewChip({ drop }) {
  const ref = useRef(null)
  const [phase, setPhase] = useState('wait')
  useEffect(() => {
    const born = drop.at + DROP_CHIP_DELAY - Date.now()
    const left = born + NEW_CHIP_MS
    const t0 = setTimeout(() => setPhase('on'), Math.max(0, born))
    const t1 = setTimeout(() => setPhase('fading'), Math.max(0, left))
    const t2 = setTimeout(() => setPhase('off'), Math.max(0, left + NEW_CHIP_FADE_MS))
    return () => { clearTimeout(t0); clearTimeout(t1); clearTimeout(t2) }
  }, [drop.at])
  useEffect(() => { if (phase === 'on') popIn(ref.current) }, [phase])
  if (phase === 'wait' || phase === 'off') return null
  const lag = Number(drop.lag)
  return (
    <span ref={ref} style={{
      ...PILL, fontSize: 9, fontWeight: 800, letterSpacing: '0.6px', color: '#ffffff',
      background: 'linear-gradient(180deg, #a78bfa, #6d28d9)', boxShadow: '0 0 10px rgba(167,139,250,.55)',
      opacity: phase === 'fading' ? 0 : 1, transition: `opacity ${NEW_CHIP_FADE_MS}ms ease`,
    }}>
      NEW{Number.isFinite(lag) && lag > 0 ? ` · ${Math.round(lag)}s` : ''}
    </span>
  )
}

// Глазик, капля цвета фона и иконка модели — поверх карточки.
// Глазик вынесен из карточки: вложенные <a> недопустимы, а главное —
// переход по ссылке t.me/nft Телеграм перехватывает сам и показывает
// превью подарка поверх приложения, так же как по ссылке в чате.
// Через WebApp.openTelegramLink это не работает: с 20.07.2026 (Bot API 10.2)
// вызовы методов Mini App молча игнорируются при несовпадении origin.
function CardEye({ item, modelIcons, onEye }) {
  const backdropName = item.attributes?.Backdrop
  const backdropColor = backdropName ? backdropCss(backdropName) : null
  // Слаг подарка: только латиница и цифры, # → - (как giftnames.tme_slug на сервере):
  // "Voodoo Doll #11490" → "VoodooDoll-11490", "Durov’s Cap #5" → "DurovsCap-5",
  // "B-Day Candle #12" → "BDayCandle-12" (07.12.2026: кривой апостроф и дефис ломали ссылку)
  const giftUrl = `https://t.me/nft/${item.name.replace(/[^A-Za-z0-9#]/g, '').replace('#', '-')}`
  return (
    <>
      <a
        href={giftUrl}
        data-no-target
        onClick={() => onEye?.(item)}
        aria-label={`Показать подарок ${item.name}`}
        style={{
          // зона нажатия больше рисунка
          ...onRow((item.model ? EYE_LEFT : EYE_LEFT_NO_MODEL) - EYE_HIT_X),
          width: EYE_SIZE + 2 * EYE_HIT_X, height: EYE_SIZE + 2 * EYE_HIT_Y,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          cursor: 'pointer', padding: 0,
          textDecoration: 'none',
          WebkitTapHighlightColor: 'transparent',
        }}
      >
        <span style={{
          width: EYE_SIZE, height: EYE_SIZE,
          boxSizing: 'border-box',
          borderRadius: '50%',
          // сплошной фон: узор карточки сквозь глазик не просвечивает
          background: 'linear-gradient(145deg, #3a2470 0%, #1f1440 100%)',
          border: '1px solid rgba(139,92,246,0.55)',
          boxShadow: '0 0 8px rgba(139,92,246,0.3), 0 2px 4px rgba(0,0,0,0.4)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(196,181,253,0.85)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
            <circle cx="12" cy="12" r="3"/>
          </svg>
        </span>
      </a>

      {backdropColor && (
        // тонкая глубоко-чёрная рамка, внутри — глянцевая капля цвета фона
        <div
          title={backdropName}
          style={{
            ...onRow(item.model ? DROP_LEFT : EYE_LEFT_NO_MODEL + EYE_SIZE + 6),
            width: DROP_SIZE, height: DROP_SIZE,
            boxSizing: 'border-box',
            borderRadius: '50%',
            border: '1px solid #000',
            // свечение цветом фона — чтобы цвет читался ярче на тёмной карточке
            boxShadow: `0 0 9px ${backdropColor}aa, 0 2px 4px rgba(0,0,0,0.5)`,
          }}
        >
          <div style={{
            width: '100%', height: '100%',
            borderRadius: '50%',
            // маленький мягкий блик, без затемнения — цвет остаётся чистым
            background: `radial-gradient(circle at 32% 28%, rgba(255,255,255,0.35) 0%, rgba(255,255,255,0) 30%), ${backdropColor}`,
          }} />
        </div>
      )}

      {/* иконка модели подарка; если картинки нет — просто не показываем */}
      {item.model && (
        <ModelIcon name={item.model} size={ICON_SIZE} icons={modelIcons} placeholder={false} style={{
          ...onRow(ICON_LEFT, '50%'),      // крупная — по центру карточки, а не строки
          filter: 'drop-shadow(0 2px 4px rgba(0,0,0,0.6))',
          pointerEvents: 'none',
        }} />
      )}
    </>
  )
}
