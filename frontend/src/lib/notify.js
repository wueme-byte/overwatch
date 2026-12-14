// Короткое сообщение внизу экрана (13.12.2026, п.11 списка улучшений): действие человека не прошло —
// он должен это увидеть, а не гадать, почему ничего не случилось. notify('…') из любого места;
// показывает <Toaster /> (components/Toaster.jsx), один на всё приложение.

const listeners = new Set()

export function notify(text) {
  for (const fn of listeners) fn(text)
}

export function onNotify(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export const FAILED = 'Didn’t go through — check the connection and try again'
