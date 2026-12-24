import { useEffect, useRef, useState } from 'react'
import Dec from './Dec'
import PriceLine from './PriceLine'
import gramLogo from '../../../assets/markets/gram.png'
import { fmtTon, thumb } from '../fmt'
import { ringSegments, REGULAR } from '../ringLayout'

/* Кольцо-прицел: КОЛЛЕКЦИИ по кругу. Переключатель над кольцом (mode):
   'value' — длина куска = доля в стоимости, 'count' — доля по количеству подарков.
   На кольце ВСЕ коллекции NFT (без ограничения, 09.12). Серый кусок — только неулучшенные
   подарки (regular): у них нет рыночной цены, поэтому он есть лишь в режиме COUNT, а в VALUE
   сжимается в ноль. Набор кусков и их порядок (по стоимости) при переключении не меняются —
   меняется только длина, и кольцо плавно перетекает: дуги через
   transition stroke-dasharray, картинки и подписи — поворотом вокруг центра (едут по дуге).
   У куска — картинка самого дорогого подарка коллекции и подпись: в режиме COUNT — количество
   «×N», в режиме VALUE — стоимость коллекции в долларах (курса нет — тоже «×N»).
   Длина куска НЕ строго пропорциональна (09.12): каждый ненулевой кусок сначала получает
   MIN_ARC px (помещается картинка, видно каждую коллекцию), остаток кольца делится по
   настоящим долям. Числа (×N, $, проценты в центре и в списке) — точные.
   Картинки — либо ВСЕ на самих кусках (если каждому хватает места, ON_RING), либо ВСЕ на
   орбите вокруг кольца в два ряда «в шахматку» с тонкой линией к своему куску (09.12: смесь
   «часть на кольце, часть рядом» выглядела непоследовательно). На орбите у широких кусков
   картинка крупнее (до ORBIT_BIG), у узких — по месту в ряду.
   Тап по куску — коллекция в центре; повторный — снять. Ведение пальцем по кольцу (начатое
   на кольце или орбите) выбирает коллекцию под пальцем, с вибрацией на каждом переходе;
   касание мимо кольца — обычная прокрутка страницы.
   Подписи — у КАЖДОГО куска: VALUE — сумма коллекции в $, COUNT — «×N». Где они стоят:
   * снаружи кольца (так приятнее глазу), если коллекций ≤ OUTSIDE_MAX и каждая подпись целиком
     помещается над своим куском в ОБОИХ режимах — чтобы при переключении не прыгала;
   * иначе — компактно внутри кольца по радиусу, как цифры на циферблате (по кругу каждой нужна
     лишь высота строки, поэтому помещаются и 60–100 коллекций); шрифт — по ширине куска.
   Крутится только шкала по краю — отдельным слоем (transform), остальное неподвижно.

   Появление (stage: pre → run → done), «механическая сборка» под раскрытие штаба:
   шкала проворачивается на место, прорисовываются прицел и дорожка, куски по очереди
   защёлкиваются (дуга растёт), на каждом выскакивает картинка, потом подписи «×N»;
   цифры в центре расшифровываются (Dec). После сборки задержки снимаются — переключение
   VALUE/COUNT идёт обычным плавным переходом. */

const OUTSIDE_MAX = 12   // коллекций: больше — подписи только внутри
const ORBIT_BIG = 28   // px: самая крупная картинка на орбите
const ON_RING = 22   // px: картинка такого размера помещается на сам кусок, меньше — на орбиту
const TOTAL_MAX = 40  // px: самый крупный размер суммы в центре
const BOOT_AT = 450   // мс от появления кольца: штаб в это время ещё раскрывается кругом
const BOOT_SEGS = 750 // за сколько мс защёлкиваются все куски
const BOOT_END = 2200 // после этого — обычный режим
const SNAP = 'cubic-bezier(.7,0,.25,1)'
const POP = 'cubic-bezier(.3,1.7,.5,1)'
const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function AssetRing({ size, slices, colors, mode, tonUsd, regular, total, change, count, series, selected, onSelect }) {
  const S = size, c = S / 2, W = 16
  // картинка на куске: чем меньше коллекций, тем крупнее (10.12) — у 1–2 коллекций кольцо
  // почти пустое; на узком куске всё равно не шире его самого (fit ниже)
  const n = slices.length
  const A = [[2, 56], [4, 50], [8, 44]].find(([max]) => n <= max)?.[1] ?? 34
  const [stage, setStage] = useState(() => (reduced() ? 'done' : 'pre'))

  useEffect(() => {
    if (reduced()) return
    let r2 = 0
    const r1 = requestAnimationFrame(() => { r2 = requestAnimationFrame(() => setStage('run')) })
    const t = setTimeout(() => setStage('done'), BOOT_END)
    return () => { cancelAnimationFrame(r1); cancelAnimationFrame(r2); clearTimeout(t) }
  }, [])
  const pre = stage === 'pre', run = stage === 'run'
  const R = S / 2 - 54, C = 2 * Math.PI * R

  const GAP = slices.length + (regular ? 1 : 0) > 1 ? 3 : 0
  // куски для режима m: значение, длина (минимум каждому ненулевому, остаток — по долям), подпись
  const layout = m => ringSegments({ slices, regular, colors, mode: m, tonUsd, C })
  const { sg: segs, minL: minLen } = layout(mode)
  const lens = segs.map(s => s.len)
  // хоть одной картинке тесно на куске — все картинки на орбиту
  const allOrbit = segs.some(s => s.s && Math.min(A, s.len - GAP - 2) < ON_RING)
  // снаружи — только если в обоих режимах каждая подпись помещается над своим куском
  const RC = R + W / 2 + A / 2 + 14                    // радиус подписи снаружи (за картинкой)
  const chipW = t => t.length * 6.6 + 16               // ширина «пилюли» с текстом
  const outside = slices.length <= OUTSIDE_MAX && ['value', 'count'].every(m =>
    layout(m).sg.every(s => s.len === 0 || s.len * RC / R >= chipW(s.label) + 4))

  // положение на кольце поворотом вокруг центра: при смене длин картинки едут по дуге
  // scale — в конце: картинка раскрывается на своём месте, а не вылетает из центра
  // dx — сдвиг внутрь, если подпись у края вылезает за экран (функции те же — переход плавный)
  const around = (deg, r, sc = 1, dx = 0, dy = 0) => ({ transform: `translate(-50%, -50%) rotate(${deg}deg) translateY(${-r}px) rotate(${-deg}deg) translate(${dx}px, ${dy}px) scale(${sc})` })

  const step = Math.min(110, BOOT_SEGS / Math.max(segs.length, 1))
  let at = 0, orbitRow = 0
  const ranges = []                                    // [начало, конец, ключ] по длине кольца — для пальца
  const rLab = R - W / 2 - 5                           // подписи: от внутреннего края кольца к центру
  const arcs = [], hits = [], marks = []
  segs.forEach((s, i) => {
    const len = lens[i], deg = (at + len / 2) / C * 360
    const d = BOOT_AT + i * step                                  // когда защёлкивается этот кусок
    const dash = {
      strokeDasharray: `${pre ? 0 : Math.max(len - GAP, 0).toFixed(1)} ${C.toFixed(1)}`,
      strokeDashoffset: (-(at + GAP / 2)).toFixed(1),
      ...(run && { transition: `stroke-dasharray .34s ${SNAP} ${d}ms` }),
    }
    const key = s.key, sel = selected === key
    arcs.push(<circle key={key} cx={c} cy={c} r={R} stroke={s.col} className="hqr-seg" style={dash} />)
    hits.push(<circle key={key} cx={c} cy={c} r={R} stroke={s.col} style={dash}
      className="hqr-seg hqr-arc" opacity={selected && !sel ? 0.35 : 1}
      onClick={() => onSelect(sel ? null : key)} />)
    const fit = Math.min(A, len - GAP - 2)                       // картинка не шире своего куска
    const onRing = !allOrbit && fit >= ON_RING
    const a = onRing ? fit : 0
    if (s.s) {
      // узкий кусок — картинка на орбите: два ряда по очереди, размер — по месту в ряду
      const row = onRing ? 0 : orbitRow++ % 2
      const ro = R + W / 2 + (row ? 31 : 14)
      // на орбите: соседи в том же ряду — через кусок, поэтому места примерно (len + minLen)
      const o = onRing ? a : Math.max(0, Math.min(ORBIT_BIG, (len + minLen) * ro / R - 3, row ? ORBIT_BIG : 24))
      const show = o >= 11
      const rImg = onRing ? R : ro
      if (!onRing && show) {
        marks.push(<i key={'l' + key} className="hqr-lead"
          style={{ height: rImg - o / 2 - (R + W / 2), background: s.col, opacity: pre ? 0 : 0.55,
            transform: `rotate(${deg}deg) translateY(${-(rImg - o / 2)}px)`,
            ...(run && { transition: `opacity .3s ${d + 240}ms` }) }} />)
      }
      marks.push(<button key={'g' + key} className={`hqr-gv${sel ? ' sel' : ''}${onRing ? '' : ' orb'}`} aria-label={s.s.name}
        aria-pressed={sel} onClick={() => onSelect(sel ? null : key)}
        style={{ ...around(deg, rImg, pre ? 0 : 1), width: o, height: o, opacity: show ? 1 : 0, pointerEvents: show ? undefined : 'none',
          ...(run && { transition: `transform .4s ${POP} ${d + 240}ms` }),
          backgroundImage: `url(${thumb(s.s.top.image)})` }} />)
    }
    ranges.push([at, at + len, key])
    const label = s.label
    if (outside) {
      // подпись снаружи — «пилюля» над куском; у края экрана сдвигается внутрь
      const rc = R + W / 2 + Math.max(a, 14) / 2 + 14
      const x = c + rc * Math.sin(deg * Math.PI / 180), half = chipW(label) / 2
      const dx = Math.max(half + 2 - x, 0) - Math.max(x + half + 2 - S, 0)
      // у края экрана подпись сдвинута внутрь и встала бы на свою картинку (10.12) —
      // тогда она над картинкой или под ней; иначе остаётся на месте
      const sin = Math.sin(deg * Math.PI / 180), cos = Math.cos(deg * Math.PI / 180)
      const onImg = a && Math.abs(x + dx - (c + R * sin)) < half + a / 2 && Math.abs((rc - R) * cos) < 10 + a / 2
      const dy = dx && onImg ? (cos > 0 ? -1 : 1) * (a / 2 + 12) : 0
      marks.push(<span key={'c' + key} className="hqr-ch"
        style={{ ...around(deg, rc, 1, dx, dy), opacity: len > 0 && !pre ? (selected && !sel ? 0.35 : 1) : 0,
          ...(run && { transition: `opacity .3s ${BOOT_AT + BOOT_SEGS + 250 + i * 40}ms` }),
          color: s.s ? s.col : '#cbd5d0', borderColor: s.s ? s.col + '88' : '#cbd5d055' }}>{label}</span>)
      at += len
      return
    }
    // подпись по радиусу внутри кольца; на левой половине — развёрнута, чтобы читалась
    // у куска с картинкой прямо на кольце подпись начинается за картинкой, чтобы не прятаться под ней
    const rL = s.s && onRing ? Math.min(rLab, R - a / 2 - 4) : rLab
    const room = len * rL / R                             // высота строки, которая есть у куска
    const fs = Math.max(7, Math.min(10.5, room - 1.5))
    const flip = deg > 180 ? 180 : 0
    marks.push(<span key={'c' + key} className="hqr-lab"
      style={{ fontSize: fs, color: s.s ? s.col : '#a3acb8', opacity: room >= 7.5 && len > 0 && !pre ? (selected && !sel ? 0.3 : 1) : 0,
        transform: `rotate(${deg - 90}deg) translateX(${rL}px) rotate(${flip}deg) translate(${flip ? '0%' : '-100%'}, -50%)`,
        ...(run && { transition: `opacity .3s ${BOOT_AT + BOOT_SEGS + 200 + i * 15}ms` }) }}>{label}</span>)
    at += len
  })

  const ticks = Array.from({ length: 72 }, (_, i) => {
    const a = i / 72 * 2 * Math.PI, r1 = R + W / 2 + 24, r2 = r1 + (i % 6 ? 4 : 9)
    return <line key={i} x1={(c + r1 * Math.cos(a)).toFixed(1)} y1={(c + r1 * Math.sin(a)).toFixed(1)}
      x2={(c + r2 * Math.cos(a)).toFixed(1)} y2={(c + r2 * Math.sin(a)).toFixed(1)}
      stroke={`rgba(52,224,122,${i % 6 ? 0.25 : 0.6})`} />
  })
  const cross = `M${c} ${c - R + W / 2 + 6}v14M${c} ${c + R - W / 2 - 6}v-14M${c - R + W / 2 + 6} ${c}h14M${c + R - W / 2 - 6} ${c}h-14`
  // ведение пальцем: угол касания → кусок под ним
  const boxRef = useRef(null)
  const scrub = useRef(null)          // { last, moved } пока палец ведёт по кольцу
  const pick = (e, start) => {
    const b = boxRef.current.getBoundingClientRect()
    const dx = e.clientX - b.left - c, dy = e.clientY - b.top - c, r = Math.hypot(dx, dy)
    if (start && (r < R - W / 2 - 8 || r > R + W / 2 + 46)) return null
    const pos = ((Math.atan2(dx, -dy) + 2 * Math.PI) % (2 * Math.PI)) / (2 * Math.PI) * C
    return ranges.find(([f, t]) => pos >= f && pos < t)?.[2] ?? null
  }
  const onDown = e => {
    const k = pick(e, true)
    scrub.current = k ? { last: k, moved: false, x: e.clientX, y: e.clientY } : null
  }
  const onMove = e => {
    const st = scrub.current
    if (!st) return
    if (!st.moved && Math.hypot(e.clientX - st.x, e.clientY - st.y) < 6) return
    st.moved = true
    const k = pick(e, false)
    if (k && k !== st.last) {
      st.last = k
      onSelect(k)
      try { window.Telegram?.WebApp?.HapticFeedback?.selectionChanged() } catch { /* без вибро */ }
    }
  }
  const onUp = () => { setTimeout(() => { scrub.current = null }, 0) }
  // после ведения пальцем не считать отпускание тапом (иначе снимет выбор)
  const onClickCapture = e => { if (scrub.current?.moved) { e.stopPropagation(); e.preventDefault() } }
  useEffect(() => {
    const el = boxRef.current
    // пока палец ведёт по кольцу — страница не прокручивается
    const block = e => { if (scrub.current?.moved || (scrub.current && e.cancelable)) e.preventDefault() }
    el.addEventListener('touchmove', block, { passive: false })
    return () => el.removeEventListener('touchmove', block)
  }, [])

  // общая сумма в центре — крупно (10.12), но всегда внутри круга: размер шрифта по длине
  // числа (моноширинный: знак ≈ 0.6 размера) вместе со значком GRAM (0.7 размера) и зазором
  const totalText = fmtTon(total)
  const ctrW = (R - W / 2 - 44) * 2
  const totalSize = Math.min(TOTAL_MAX, Math.floor((ctrW - 6) / (totalText.length * 0.6 + 0.7)))

  const sel = slices.find(s => s.key === selected)
  const nAll = slices.reduce((a, s) => a + s.count, 0) + (regular || 0)   // все подарки на кольце COUNT
  const up = change && change.pct >= 0
  // прибыль/убыток в TON: процент — по флору коллекций за неделю (hq.py), применяем его
  // к нынешней сумме: неделю назад она была total / (1 + pct)
  const delta = change ? total - total / (1 + change.pct / 100) : 0

  return (
    <div className="hqr" data-stage={stage} style={{ width: S, height: S }} ref={boxRef}
      onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
      onClickCapture={onClickCapture}>
      <svg className="hqr-svg" viewBox={`0 0 ${S} ${S}`} aria-hidden="true">
        <circle className="hqr-b-o" cx={c} cy={c} r={R + W / 2 + 10} fill="none" stroke="rgba(52,224,122,.22)" strokeDasharray="2 6" />
        <path className="hqr-b-draw" pathLength="1" d={cross} stroke="rgba(52,224,122,.6)" strokeWidth="1.5" />
        <circle className="hqr-b-draw" pathLength="1" cx={c} cy={c} r={R} fill="none" stroke="rgba(255,255,255,.05)" strokeWidth={W}
          transform={`rotate(-90 ${c} ${c})`} />
        <g transform={`rotate(-90 ${c} ${c})`} fill="none" strokeWidth={W} opacity=".55" style={{ filter: 'blur(6px)' }}>{arcs}</g>
        <g transform={`rotate(-90 ${c} ${c})`} fill="none" strokeWidth={W}>{hits}</g>
        <circle className="hqr-b-o" cx={c} cy={c} r={R - W / 2 - 8} fill="rgba(8,10,14,.9)" stroke="rgba(52,224,122,.25)" />
      </svg>
      <div className="hqr-tk" aria-hidden="true">
        <div className="hqr-spin"><svg viewBox={`0 0 ${S} ${S}`}>{ticks}</svg></div>
      </div>
      {marks}
      <div className="hqr-ctr" style={{ width: ctrW }}>
        <div className="hqr-tv" style={{ '--tv': `${totalSize}px` }}><Dec text={totalText} delay={BOOT_AT + 100} /><img className="hqr-b-in" src={gramLogo} alt="GRAM" title="GRAM" /></div>
        {/* та же сумма в долларах — чтобы её было с чем сравнить подписи $ на кольце */}
        {tonUsd > 0 && <div className="hqr-usd"><Dec text={`≈ $${Math.round(total * tonUsd).toLocaleString('en-US')}`} delay={BOOT_AT + 180} /></div>}
        {/* пока выбрана коллекция, строку убираем — центр компактнее и не наезжает на подписи */}
        {!selected && <div className="hq-lb" style={{ marginTop: 4 }}><Dec text={`${count} NFT · TOTAL`} delay={BOOT_AT + 250} /></div>}
        {/* как в кошельках: сумма прибыли цветом и залитая плашка с процентом; период всегда 7D
            (истории пока чуть меньше недели — через день будет ровно неделя) */}
        {change && (
          <div className={`hqr-chg${up ? '' : ' dn'}`}>
            <b><Dec text={`${up ? '+' : '−'}${fmtTon(Math.abs(delta))}`} delay={BOOT_AT + 400} /></b>
            <span className="hqr-b-in"><Dec text={`${up ? '+' : '−'}${Math.abs(change.pct).toFixed(2)}%`} delay={BOOT_AT + 450} /></span>
            <i>7D</i>
          </div>
        )}
        {/* выбрана коллекция: несколько штук — «Plush Pepes ×5» и сумма; одна — сам подарок.
            «≈» — на его фоне ничего не продаётся, цена по флору коллекции */}
        {/* выбор в центре: key — чтобы при каждой новой коллекции текст заново расшифровывался (Dec),
            а линия цены прорисовывалась слева направо */}
        {selected === REGULAR
          ? <div className="hqr-pk" key={REGULAR}>
              <b className="hqr-nm"><Dec text="Regular gifts" /> <em>×{regular}</em></b>
              <span><Dec text={`${(regular / nAll * 100).toFixed(1)}%`} delay={90} /> <em>of gifts · not upgraded, no market price</em></span></div>
          : sel
          ? <div className="hqr-pk" key={`${sel.key}|${mode}`}>
              <b className="hqr-nm"><Dec text={sel.count > 1 ? sel.name : `${sel.top.title} #${sel.top.number}`} />{sel.count > 1 && <> <em>×{sel.count}</em></>}</b>
              {mode === 'count'
                ? <span><Dec text={`×${sel.count} · ${(sel.count / nAll * 100).toFixed(1)}%`} delay={90} /> <em>of gifts</em></span>
                : <span><Dec text={`${sel.count === 1 && sel.top.price_by === 'collection' ? '≈ ' : ''}${fmtTon(sel.value)} TON · ${(sel.value / total * 100).toFixed(1)}%`} delay={90} /> <em>of value</em></span>}
              {/* один подарок на Black: рядом флор той же модели на обычном фоне */}
              {sel.count === 1 && sel.top.backdrop === 'Black' && sel.top.model_floor > 0 && (
                <div className="hqr-cmp">
                  <span><i>BLACK</i><b><Dec text={fmtTon(sel.top.floor_ton)} delay={180} /></b></span>
                  <span><i>REGULAR</i><b className="reg"><Dec text={fmtTon(sel.top.model_floor)} delay={230} /></b></span>
                </div>
              )}
              <PriceLine points={series?.[sel.key]} /></div>
          : <div className="hqr-pk mut"><Dec text={slices.length ? 'TAP A GIFT' : 'NO GIFTS YET'} delay={BOOT_AT + 600} /></div>}
      </div>
    </div>
  )
}
