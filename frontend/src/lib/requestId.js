// Номер запроса: пропала связь, человек нажал ещё раз — номер тот же, и сервер не сделает второй раз.
// ref — useRef(null) экрана; what — что просим (строка или число): поменялось — номер новый.
export function requestId(ref, what) {
  if (ref.current?.what !== what) ref.current = { what, id: `${Date.now()}-${Math.random().toString(36).slice(2)}` }
  return ref.current.id
}
