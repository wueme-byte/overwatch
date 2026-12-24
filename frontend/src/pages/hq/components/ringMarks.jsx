import { thumb } from '../fmt'

/* Что стоит у каждого куска кольца (AssetRing): картинка подарка и подпись.
   p — кусок: s (данные из ringSegments), i — по счёту, len — длина дуги, deg — угол середины,
       d — когда защёлкивается, key, sel — выбран, onRing — картинка на самом куске, a — её размер там;
   g — кольцо: S — сторона, c — центр, R — радиус, W — толщина, minLen, стадия (pre, run), selected. */

export const BOOT_AT = 450   // мс от появления кольца: штаб в это время ещё раскрывается кругом
export const BOOT_SEGS = 750 // за сколько мс защёлкиваются все куски
const ORBIT_BIG = 28   // px: самая крупная картинка на орбите
const POP = 'cubic-bezier(.3,1.7,.5,1)'

export const chipW = t => t.length * 6.6 + 16               // ширина «пилюли» с текстом

// положение на кольце поворотом вокруг центра: при смене длин картинки едут по дуге
// scale — в конце: картинка раскрывается на своём месте, а не вылетает из центра
// dx — сдвиг внутрь, если подпись у края вылезает за экран (функции те же — переход плавный)
const around = (deg, r, sc = 1, dx = 0, dy = 0) => ({ transform: `translate(-50%, -50%) rotate(${deg}deg) translateY(${-r}px) rotate(${-deg}deg) translate(${dx}px, ${dy}px) scale(${sc})` })

// подпись: не видна — 0; выбран другой кусок — бледнее
function labelOpacity(visible, p, g, dim) {
  if (!visible || g.pre) return 0
  return g.selected && !p.sel ? dim : 1
}

/** Картинка куска; на орбите (row — ряд, 0 или 1) — ещё и линия к своему куску. */
export function giftMark(p, g, row, onSelect) {
  const { s, deg, d, key, sel, onRing, a } = p
  const { R, W, pre, run } = g
  const ro = R + W / 2 + (row ? 31 : 14)
  // на орбите: соседи в том же ряду — через кусок, поэтому места примерно (len + minLen)
  const o = onRing ? a : Math.max(0, Math.min(ORBIT_BIG, (p.len + g.minLen) * ro / R - 3, row ? ORBIT_BIG : 24))
  const show = o >= 11
  const rImg = onRing ? R : ro
  const out = []
  if (!onRing && show) {
    out.push(<i key={'l' + key} className="hqr-lead"
      style={{ height: rImg - o / 2 - (R + W / 2), background: s.col, opacity: pre ? 0 : 0.55,
        transform: `rotate(${deg}deg) translateY(${-(rImg - o / 2)}px)`,
        ...(run && { transition: `opacity .3s ${d + 240}ms` }) }} />)
  }
  out.push(<button key={'g' + key} className={`hqr-gv${sel ? ' sel' : ''}${onRing ? '' : ' orb'}`} aria-label={s.s.name}
    aria-pressed={sel} onClick={() => onSelect(sel ? null : key)}
    style={{ ...around(deg, rImg, pre ? 0 : 1), width: o, height: o, opacity: show ? 1 : 0, pointerEvents: show ? undefined : 'none',
      ...(run && { transition: `transform .4s ${POP} ${d + 240}ms` }),
      backgroundImage: `url(${thumb(s.s.top.image)})` }} />)
  return out
}

/** Подпись снаружи — «пилюля» над куском; у края экрана сдвигается внутрь. */
export function outerLabel(p, g) {
  const { s, deg, a } = p
  const { S, c, R, W } = g
  const rc = R + W / 2 + Math.max(a, 14) / 2 + 14
  const sin = Math.sin(deg * Math.PI / 180), cos = Math.cos(deg * Math.PI / 180)
  const x = c + rc * sin, half = chipW(s.label) / 2
  const dx = Math.max(half + 2 - x, 0) - Math.max(x + half + 2 - S, 0)
  // у края экрана подпись сдвинута внутрь и встала бы на свою картинку (10.12) —
  // тогда она над картинкой или под ней; иначе остаётся на месте
  const onImg = a && Math.abs(x + dx - (c + R * sin)) < half + a / 2 && Math.abs((rc - R) * cos) < 10 + a / 2
  const dy = dx && onImg ? (cos > 0 ? -1 : 1) * (a / 2 + 12) : 0
  return (
    <span key={'c' + p.key} className="hqr-ch"
      style={{ ...around(deg, rc, 1, dx, dy), opacity: labelOpacity(p.len > 0, p, g, 0.35),
        ...(g.run && { transition: `opacity .3s ${BOOT_AT + BOOT_SEGS + 250 + p.i * 40}ms` }),
        color: s.s ? s.col : '#cbd5d0', borderColor: s.s ? s.col + '88' : '#cbd5d055' }}>{s.label}</span>
  )
}

/** Подпись по радиусу внутри кольца; на левой половине — развёрнута, чтобы читалась.
 *  У куска с картинкой прямо на кольце начинается за картинкой, чтобы не прятаться под ней. */
export function innerLabel(p, g) {
  const { s, deg } = p
  const { R, W } = g
  const edge = R - W / 2 - 5                           // от внутреннего края кольца к центру
  const rL = s.s && p.onRing ? Math.min(edge, R - p.a / 2 - 4) : edge
  const room = p.len * rL / R                          // высота строки, которая есть у куска
  const fs = Math.max(7, Math.min(10.5, room - 1.5))
  const flip = deg > 180 ? 180 : 0
  return (
    <span key={'c' + p.key} className="hqr-lab"
      style={{ fontSize: fs, color: s.s ? s.col : '#a3acb8', opacity: labelOpacity(room >= 7.5 && p.len > 0, p, g, 0.3),
        transform: `rotate(${deg - 90}deg) translateX(${rL}px) rotate(${flip}deg) translate(${flip ? '0%' : '-100%'}, -50%)`,
        ...(g.run && { transition: `opacity .3s ${BOOT_AT + BOOT_SEGS + 200 + p.i * 15}ms` }) }}>{s.label}</span>
  )
}
