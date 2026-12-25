// Подарки для живого глаза: каждая коллекция — сетка клеток public/glyphs/<коллекция>.bin (собирает scripts/gift_glyphs.py).
// На клетку 4 байта: глубина (0 — пусто) и цвет. Картинок на экране нет, подарок складывается из символов.
export const COLS = 54, ROWS = 34
const DEEP = 0.21                          // насколько фигура выпуклая (доля её полуширины)

export const glyphKey = collection => collection.toLowerCase().replace(/[^a-z0-9]/g, '')

/** Байты файла → [[x, y, z, nx, ny, nz, r, g, b], …], x и y от −1 до 1, сверху вниз. */
export function cellsOf(bytes) {
  const z = (i, j) => (i < 0 || j < 0 || i >= COLS || j >= ROWS ? 0 : bytes[(j * COLS + i) * 4] / 255 * DEEP)
  const out = []
  for (let j = 0; j < ROWS; j++) for (let i = 0; i < COLS; i++) {
    const at = (j * COLS + i) * 4
    if (!bytes[at]) continue
    const gx = (z(i + 1, j) - z(i - 1, j)) / (4 / COLS), gy = (z(i, j + 1) - z(i, j - 1)) / (4 / ROWS), n = Math.hypot(gx, gy, 1)
    out.push([(i + .5) / COLS * 2 - 1, 1 - (j + .5) / ROWS * 2, z(i, j), -gx / n, gy / n, 1 / n, bytes[at + 1], bytes[at + 2], bytes[at + 3]])
  }
  return out
}

const ready = new Map()
/** Клетки коллекции или null (новой коллекции ещё нет в наборе, нет сети) — тогда глаз просто не превращается. */
export function loadShape(collection) {
  const key = glyphKey(collection)
  if (!ready.has(key)) {
    ready.set(key, fetch(`${import.meta.env.BASE_URL}glyphs/${key}.bin`)
      .then(async r => {
        const b = r.ok ? new Uint8Array(await r.arrayBuffer()) : null
        return b?.length === COLS * ROWS * 4 ? cellsOf(b) : null
      })
      .catch(() => { ready.delete(key); return null }))      // сеть моргнула — в другой раз спросим снова
  }
  return ready.get(key)
}
