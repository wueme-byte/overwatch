import { lazy, Suspense, useState } from 'react'
import AssetRing from './AssetRing'
import Dec from './Dec'
import ShareButton from './ShareButton'
import Trade from './Trade'
// кошелёк (TON Connect ≈600 КБ) догружается отдельно — кольцо показывается, не дожидаясь его
const WalletButton = lazy(() => import('./WalletButton'))

// стрелка на плашках ALL GIFTS LIST и STATS: на них можно нажать (12.12)
const Chevron = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
)

/* Portfolio, когда подарки уже пришли: переключатель и кошелёк, кольцо, BUY / SELL, входы в листы.
   onOpen('list' | 'info') — открыть лист поверх штаба. */
export default function Inventory({ data, slices, colors, ringSize, picked, onPick, onOpen }) {
  const [mode, setMode] = useState('value')       // кольцо по стоимости или по количеству
  return (
    <>
      {/* переключатель-«капсула»: подложка переезжает под выбранное слово */}
      {/* 20.12: VALUE/COUNT — слева под PORTFOLIO, кошелёк — справа под логином */}
      <div className="hq-mode-wrap">
        <div className="hq-mode" role="group" aria-label="Ring by" data-mode={mode}>
          <i className="hq-mode-thumb" aria-hidden="true" />
          {['value', 'count'].map(m => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{m.toUpperCase()}</button>
          ))}
        </div>
        <Suspense fallback={<span className="hq-wallet" aria-hidden="true">CONNECT WALLET</span>}><WalletButton /></Suspense>
      </div>
      <div className="hq-ringwrap">
        <AssetRing size={ringSize} slices={slices} colors={colors} mode={mode} tonUsd={data.ton_usd} regular={data.regular} total={data.total_ton}
          change={data.change} count={data.gifts.length} series={data.series}
          selected={picked} onSelect={onPick} />
        {/* «поделиться» — в свободном правом нижнем углу у кольца (место выбрал владелец 14.12) */}
        {data.gifts.length > 0 && <ShareButton />}
      </div>
      {/* выбран подарок — BUY / SELL (14.12) */}
      <Trade slice={slices.find(s => s.key === picked)} gifts={data.gifts} />
      {data.gifts.length > 0 && (
        <div className="hq-plates">
          <button className="hq-plate" onClick={() => onOpen('list')}>
            <b><Dec text="ALL GIFTS LIST" delay={1300} /><Chevron /></b><small><Dec text={`${data.gifts.length} NFT · ${slices.length} COLLECTIONS`} delay={1400} /></small>
          </button>
          <button className="hq-plate" onClick={() => onOpen('info')}>
            <b><Dec text="STATS" delay={1350} /><Chevron /></b><small><Dec text="TOP · AVERAGE · WEEK" delay={1450} /></small>
          </button>
        </div>
      )}
      {data.gifts.length === 0 && (
        <p className="hq-empty">Only gifts shown on your Telegram profile are visible here.</p>
      )}
    </>
  )
}
