import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { createHash } from 'node:crypto'
import { oldPhones } from './oldPhones.js'

// Чужой скрипт на странице не запустится (аудит, 26.12.2026): только наши файлы, telegram.org и встроенные
// скрипты index.html — по их хешу. Хеш считается при сборке, вручную ничего обновлять не надо.
const csp = () => ({
  name: 'csp',
  apply: 'build',
  transformIndexHtml: {
    order: 'post',
    handler: html => {
      const hashes = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
        .map(m => `'sha256-${createHash('sha256').update(m[1]).digest('base64')}'`)
      const rules = `script-src 'self' https://telegram.org ${hashes.join(' ')}; object-src 'none'; base-uri 'self'; form-action 'self'`
      return html.replace('<meta charset="UTF-8" />', `<meta charset="UTF-8" />\n    <meta http-equiv="Content-Security-Policy" content="${rules}" />`)
    },
  },
})

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), csp()],
  css: { postcss: { plugins: [oldPhones()] } },
  base: mode === 'production' ? '/' : '/overwatch/',
}))
