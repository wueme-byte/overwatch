// Инструменты Equipment (задумка 10.12.2026, макет «Инструменты Overwatch»). Пока ни один
// не работает — экран показывает их как «скоро». Всё бесплатно: оплату вводить потом,
// когда наберётся аудитория (решение пользователя 10.12).
// 11.12: убраны Fresh listing, Portfolio guard, Burn watch (решение пользователя).
// Цвета — у каждого свой и заметно разный (зелёный, голубой, жёлтый, розовый, белый, красный,
// оранжевый), чтобы инструмент узнавался с одного взгляда.
//   short — метка в логе и стойке на картинке карточки (EquipmentVisual)
//   icon  — путь SVG 24×24, обводкой
// TARGET (14.12.2026) включается здесь, одной строкой: и плитка в Equipment, и долгое нажатие в Search
export const TARGET_ON = true

const ALL = [
  { id: 'model', short: 'MDL', name: 'Under model', color: '#38bdf8', what: 'Cheaper than its own model',
    icon: 'M3 7l6 6 4-4 8 8M15 17h6v-6' },
  { id: 'arb', short: 'ARB', name: 'Arbitrage', color: '#facc15', what: 'Buy here, sell there',
    icon: 'M4 8h14l-3-3M20 16H6l3 3' },
  { id: 'rares', short: 'RAR', name: 'Rares', color: '#e879f9', what: 'Rare model, common price',
    icon: 'M12 3l8 5-8 5-8-5 8-5zM4 13l8 5 8-5' },
  // 23.12: для людей — Search Alert (имя Sniper путали бы с Number Sniper); id прежний
  // 15.12 владелец: Sniper — четвёртым в первом ряду (сетка по 4)
  { id: 'sniper', short: 'SRC', name: 'Search Alert', color: '#34e07a', what: 'Your search, watched 24/7',
    icon: 'M12 4a8 8 0 100 16 8 8 0 000-16zM12 2v4M12 18v4M2 12h4M18 12h4' },
  { id: 'black', short: 'BLK', name: 'Black hunter', color: '#e8efe9', what: 'Black backdrop, normal price',
    icon: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 3v18' },
  { id: 'dip', short: 'DIP', name: 'Floor drop', color: '#f87171', what: 'The price falls fast',
    icon: 'M3 6l6 6 4-4 8 8M21 10v6h-6' },
  { id: 'numbers', short: 'NUM', name: 'Numbers', color: '#fb923c', what: 'Special numbers, your price',
    icon: 'M5 9h14M5 15h14M10 4L8 20M16 4l-2 16' },
  // 14.12: один конкретный подарок — ставится в Search долгим нажатием на лот (значок — мишень,
  // не прицел: прицел у Sniper). dev — пока сервер не готов, только в разработке
  { id: 'target', short: 'TGT', name: 'TARGET', color: '#ff4d5e', what: 'One gift, every move', dev: !TARGET_ON,
    icon: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 7.5a4.5 4.5 0 100 9 4.5 4.5 0 000-9zM12 11a1 1 0 100 2 1 1 0 000-2z' },
]

export const TOOLS = ALL.filter(t => !t.dev || import.meta.env.DEV)
