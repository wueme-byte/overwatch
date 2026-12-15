// Что сейчас открыто внутри экрана (15.12.2026): коллекция в Search — для отметки «я тут» (Presence.jsx).
let detail = null
const subs = new Set()

export const hereDetail = () => detail

export function setHereDetail(value) {
  if (value === detail) return
  detail = value
  subs.forEach(f => f())
}

export function onHereDetail(f) {
  subs.add(f)
  return () => subs.delete(f)
}
