// Инструменты оружейной (Loadout.jsx). Работают с 11.12 (наблюдатель на сервере, watcher.py);
// настраиваются и включаются на экране Equipment. Всё бесплатно.
// полоска: [название, заполнение %, подпись]
export const TOOLS = [
  { i: 's', n: 'SNIPER', d: 'Alerts when a lot drops under your price', c: '#34e07a',
    bars: [['SPEED', 90, '30 s'], ['RANGE', 100, '5 mkts'], ['FILTER', 70, 'model']] },
  { i: 'r', n: 'RARES', d: 'Rare model or backdrop near floor', c: '#e879f9',
    bars: [['SPEED', 90, '30 s'], ['DEPTH', 60, '≤ 1%'], ['RANGE', 100, '5 mkts']] },
  { i: 'f', n: 'MODEL FLOOR', short: 'FLOOR', d: 'Lot cheaper than its own model’s floor', c: '#38bdf8',
    bars: [['SPEED', 90, '30 s'], ['DEPTH', 60, '−8%'], ['RANGE', 100, '5 mkts']] },
  { i: 'n', n: 'NUMBERS', d: '#1, #777, #1000 — before anyone', c: '#fb923c',
    bars: [['SPEED', 90, '30 s'], ['PATTERN', 80, '777'], ['RANGE', 100, '5 mkts']] },
]
