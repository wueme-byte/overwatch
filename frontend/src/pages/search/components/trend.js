// Изменение флора за неделю по линии (Trendline, CollectionCard)
const FLAT = 0.5          // % за неделю: меньше — считаем «без изменений» (серый)

export const trendPct = pts => (pts?.length >= 2 ? (pts[pts.length - 1] - pts[0]) / pts[0] * 100 : null)
export const trendColor = pct => (pct == null || Math.abs(pct) < FLAT ? '#a1a1aa' : pct > 0 ? '#34e07a' : '#ff4d5e')
