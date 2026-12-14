import { useEffect, useState } from 'react'
import { onNotify } from '../lib/notify'

// Одно сообщение за раз, внизу, 3 секунды (lib/notify.js).
export default function Toaster() {
  const [text, setText] = useState('')
  useEffect(() => {
    let timer
    const off = onNotify(t => {
      setText(t)
      clearTimeout(timer)
      timer = setTimeout(() => setText(''), 3000)
    })
    return () => { off(); clearTimeout(timer) }
  }, [])
  if (!text) return null
  return <div className="ow-toast" role="alert">{text}</div>
}
