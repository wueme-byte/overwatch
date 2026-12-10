// Инструменты Equipment (задумка 10.12.2026, макет «Инструменты Overwatch»). Пока ни один
// не работает — экран показывает их как «скоро». Всё бесплатно: оплату вводить потом,
// когда наберётся аудитория (решение пользователя 10.12).
//   short — метка в логе и стойке на картинке карточки (EquipmentVisual)
//   icon  — путь SVG 24×24, обводкой
export const TOOLS = [
  { id: 'sniper', short: 'SNP', name: 'Sniper', color: '#34e07a', what: 'Lot drops under your price',
    icon: 'M12 4a8 8 0 100 16 8 8 0 000-16zM12 2v4M12 18v4M2 12h4M18 12h4' },
  { id: 'model', short: 'MDL', name: 'Model floor', color: '#38bdf8', what: 'Cheaper than its own model floor',
    icon: 'M3 7l6 6 4-4 8 8M15 17h6v-6' },
  { id: 'arb', short: 'ARB', name: 'Arbitrage', color: '#f59e0b', what: 'Cheaper here than the floor on another market',
    icon: 'M4 8h14l-3-3M20 16H6l3 3' },
  { id: 'rares', short: 'RAR', name: 'Rares', color: '#a78bfa', what: 'Rare model near the collection floor',
    icon: 'M12 3l8 5-8 5-8-5 8-5zM4 13l8 5 8-5' },
  { id: 'black', short: 'BLK', name: 'Black hunter', color: '#e8efe9', what: 'Black or Onyx backdrop at a regular price',
    icon: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 3v18' },
  { id: 'fresh', short: 'NEW', name: 'Fresh listing', color: '#a3e635', what: 'First minutes after a cheap listing appears',
    icon: 'M13 2L4 14h7l-1 8 9-12h-7l1-8z' },
  { id: 'dip', short: 'DIP', name: 'Floor break', color: '#f87171', what: 'Collection floor drops fast — buy the dip',
    icon: 'M3 6l6 6 4-4 8 8M21 10v6h-6' },
  { id: 'numbers', short: 'NUM', name: 'Numbers', color: '#fb923c', what: '#1, #777, #1000 before anyone',
    icon: 'M5 9h14M5 15h14M10 4L8 20M16 4l-2 16' },
  { id: 'guard', short: 'GRD', name: 'Portfolio guard', color: '#c084fc', what: 'Your gift rose, or someone undercut you',
    icon: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6l7-3z' },
  { id: 'burn', short: 'BRN', name: 'Burn watch', color: '#f472b6', what: 'Burns speeding up: supply shrinks',
    icon: 'M12 2c3 4 6 6 6 11a6 6 0 01-12 0c0-3 2-5 3-7 1 2 2 3 3 3 0-3-1-5 0-7z' },
]
