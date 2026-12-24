import { useEffect, useState } from 'react'
import RingCenter from './RingCenter'
import useRingScrub from './useRingScrub'
import { BOOT_AT, BOOT_SEGS, chipW, giftMark, innerLabel, outerLabel } from './ringMarks'
import { ringSegments } from '../ringLayout'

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
const ON_RING = 22   // px: картинка такого размера помещается на сам кусок, меньше — на орбиту
const BOOT_END = 2200 // после этого — обычный режим
const SNAP = 'cubic-bezier(.7,0,.25,1)'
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
  const outside = slices.length <= OUTSIDE_MAX && ['value', 'count'].every(m =>
    layout(m).sg.every(s => s.len === 0 || s.len * RC / R >= chipW(s.label) + 4))

  const step = Math.min(110, BOOT_SEGS / Math.max(segs.length, 1))
  let at = 0, orbitRow = 0
  const ranges = []                                    // [начало, конец, ключ] по длине кольца — для пальца
  const arcs = [], hits = [], marks = []
  const g = { S, c, R, W, minLen, pre, run, selected }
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
    const p = { s, i, len, deg, d, key, sel, onRing, a: onRing ? fit : 0 }     // кусок: где стоит и чем показан
    // узкий кусок — картинка на орбите: два ряда по очереди
    if (s.s) marks.push(...giftMark(p, g, onRing ? 0 : orbitRow++ % 2, onSelect))
    marks.push(outside ? outerLabel(p, g) : innerLabel(p, g))
    ranges.push([at, at + len, key])
    at += len
  })

  const ticks = Array.from({ length: 72 }, (_, i) => {
    const a = i / 72 * 2 * Math.PI, r1 = R + W / 2 + 24, r2 = r1 + (i % 6 ? 4 : 9)
    return <line key={i} x1={(c + r1 * Math.cos(a)).toFixed(1)} y1={(c + r1 * Math.sin(a)).toFixed(1)}
      x2={(c + r2 * Math.cos(a)).toFixed(1)} y2={(c + r2 * Math.sin(a)).toFixed(1)}
      stroke={`rgba(52,224,122,${i % 6 ? 0.25 : 0.6})`} />
  })
  const cross = `M${c} ${c - R + W / 2 + 6}v14M${c} ${c + R - W / 2 - 6}v-14M${c - R + W / 2 + 6} ${c}h14M${c + R - W / 2 - 6} ${c}h-14`
  const { boxRef, handlers } = useRingScrub({ c, R, W, C, ranges, onSelect })
  const ctrW = (R - W / 2 - 44) * 2

  return (
    <div className="hqr" data-stage={stage} style={{ width: S, height: S }} ref={boxRef} {...handlers}>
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
      <RingCenter width={ctrW} total={total} tonUsd={tonUsd} count={count} change={change} selected={selected}
        slices={slices} regular={regular} mode={mode} series={series} />
    </div>
  )
}
