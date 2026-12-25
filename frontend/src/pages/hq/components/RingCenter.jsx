import Dec from './Dec'
import PriceLine from './PriceLine'
import gramLogo from '../../../assets/markets/gram.png'
import { fmtTon } from '../fmt'
import { REGULAR } from '../ringLayout'
import { BOOT_AT } from './ringMarks'

/* Центр кольца (AssetRing): вся сумма, прибыль за неделю и то, что выбрано на кольце.
   key у выбранного — чтобы при каждой новой коллекции текст заново расшифровывался (Dec),
   а линия цены прорисовывалась слева направо. */

const TOTAL_MAX = 40  // px: самый крупный размер суммы

const pctOf = (part, whole) => `${(part / whole * 100).toFixed(1)}%`

// выбрана коллекция: несколько штук — «Plush Pepes ×5» и сумма; одна — сам подарок.
// «≈» — на его фоне ничего не продаётся, цена по флору коллекции
function PickedGifts({ sel, mode, nAll, total, points }) {
  const one = sel.count === 1, top = sel.top
  return (
    <div className="hqr-pk">
      <b className="hqr-nm"><Dec text={one ? `${top.title} #${top.number}` : sel.name} />{!one && <> <em>×{sel.count}</em></>}</b>
      {mode === 'count'
        ? <span><Dec text={`×${sel.count} · ${pctOf(sel.count, nAll)}`} delay={90} /> <em>of gifts</em></span>
        : <span><Dec text={`${one && top.price_by === 'collection' ? '≈ ' : ''}${fmtTon(sel.value)} GRAM · ${pctOf(sel.value, total)}`} delay={90} /> <em>of value</em></span>}
      {/* один подарок на Black: рядом флор той же модели на обычном фоне */}
      {one && top.backdrop === 'Black' && top.model_floor > 0 && (
        <div className="hqr-cmp">
          <span><i>BLACK</i><b><Dec text={fmtTon(top.floor_ton)} delay={180} /></b></span>
          <span><i>REGULAR</i><b className="reg"><Dec text={fmtTon(top.model_floor)} delay={230} /></b></span>
        </div>
      )}
      <PriceLine points={points} />
    </div>
  )
}

function Picked({ selected, slices, regular, mode, total, series }) {
  const nAll = slices.reduce((a, s) => a + s.count, 0) + (regular || 0)   // все подарки на кольце COUNT
  if (selected === REGULAR) {
    return (
      <div className="hqr-pk" key={REGULAR}>
        <b className="hqr-nm"><Dec text="Regular gifts" /> <em>×{regular}</em></b>
        <span><Dec text={pctOf(regular, nAll)} delay={90} /> <em>of gifts · not upgraded, no market price</em></span>
      </div>
    )
  }
  const sel = slices.find(s => s.key === selected)
  if (sel) return <PickedGifts key={`${sel.key}|${mode}`} sel={sel} mode={mode} nAll={nAll} total={total} points={series?.[sel.key]} />
  return <div className="hqr-pk mut"><Dec text={slices.length ? 'TAP A GIFT' : 'NO GIFTS YET'} delay={BOOT_AT + 600} /></div>
}

// как в кошельках: сумма прибыли цветом и залитая плашка с процентом; период всегда 7D.
// Прибыль в GRAM: процент — по флору коллекций за неделю (hq.py), применяем его
// к нынешней сумме: неделю назад она была total / (1 + pct)
function WeekChange({ pct, total }) {
  const up = pct >= 0, sign = up ? '+' : '−'
  const delta = total - total / (1 + pct / 100)
  return (
    <div className={`hqr-chg${up ? '' : ' dn'}`}>
      <b><Dec text={`${sign}${fmtTon(Math.abs(delta))}`} delay={BOOT_AT + 400} /></b>
      <span className="hqr-b-in"><Dec text={`${sign}${Math.abs(pct).toFixed(2)}%`} delay={BOOT_AT + 450} /></span>
      <i>7D</i>
    </div>
  )
}

export default function RingCenter({ width, total, tonUsd, count, change, selected, slices, regular, mode, series }) {
  // сумма — крупно (10.12), но всегда внутри круга: размер шрифта по длине числа
  // (моноширинный: знак ≈ 0.6 размера) вместе со значком GRAM (0.7 размера) и зазором
  const totalText = fmtTon(total)
  const totalSize = Math.min(TOTAL_MAX, Math.floor((width - 6) / (totalText.length * 0.6 + 0.7)))
  return (
    <div className="hqr-ctr" style={{ width }}>
      <div className="hqr-tv" style={{ '--tv': `${totalSize}px` }}><Dec text={totalText} delay={BOOT_AT + 100} /><img className="hqr-b-in" src={gramLogo} alt="GRAM" title="GRAM" /></div>
      {/* та же сумма в долларах — чтобы её было с чем сравнить подписи $ на кольце */}
      {tonUsd > 0 && <div className="hqr-usd"><Dec text={`≈ $${Math.round(total * tonUsd).toLocaleString('en-US')}`} delay={BOOT_AT + 180} /></div>}
      {/* пока выбрана коллекция, строку убираем — центр компактнее и не наезжает на подписи */}
      {!selected && <div className="hq-lb" style={{ marginTop: 4 }}><Dec text={`${count} NFT · TOTAL`} delay={BOOT_AT + 250} /></div>}
      {change && <WeekChange pct={change.pct} total={total} />}
      <Picked selected={selected} slices={slices} regular={regular} mode={mode} total={total} series={series} />
    </div>
  )
}
