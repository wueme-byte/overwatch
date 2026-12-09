// Инструменты оружейной (Loadout.jsx). ПОКА ЗАГЛУШКА: цифры — задуманные лимиты Free/Pro.
// полоска: [название, сейчас %, с Pro %, подпись]
export const TOOLS = [
  { i: 's', n: 'SNIPER', d: 'Alerts when a lot drops under your price', c: '#34e07a',
    bars: [['SPEED', 25, 100, '10 min'], ['AMMO', 10, 100, '2 slots'], ['RANGE', 83, 100, '5 mkts']] },
  { i: 'r', n: 'RARES', d: 'Rare model or backdrop near floor', c: '#a78bfa',
    bars: [['SPEED', 25, 100, '10 min'], ['DEPTH', 50, 100, '≤ 1%'], ['RANGE', 83, 100, '5 mkts']] },
  { i: 'f', n: 'MODEL FLOOR', short: 'FLOOR', d: 'Lot cheaper than its own model’s floor', c: '#38bdf8',
    bars: [['SPEED', 25, 100, '10 min'], ['DEPTH', 60, 100, '−5%'], ['RANGE', 83, 100, '5 mkts']] },
  { i: 'n', n: 'NUMBERS', d: '#1, #777, #1000 — before anyone', c: '#ffb547', lock: true,
    bars: [['SPEED', 0, 100, '1 min'], ['AMMO', 0, 100, '20'], ['RANGE', 0, 100, '6 mkts']] },
]
