// Чёткие картинки моделей (256 px) для карточки радара
export const sharpReady = new Set()       // url, которые браузер уже скачал

// Заранее, в фоне, по 3 за раз — чёткие картинки всех моделей на круге (~14 КБ каждая)
export function preloadSharp(urls) {
  let alive = true
  const queue = urls.filter(u => !sharpReady.has(u))
  const next = () => {
    if (!alive || !queue.length) return
    const url = queue.shift()
    const img = new Image()
    img.onload = () => { sharpReady.add(url); next() }
    img.onerror = next
    img.src = url
  }
  for (let i = 0; i < 3; i++) next()
  return () => { alive = false }
}
