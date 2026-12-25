import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// П1: шрифт Manrope лежит на нашем сайте (раньше — Google Fonts). Переменный: все толщины
// 200–800 в одном файле; браузер скачивает только нужные алфавиты (латиница, кириллица…)
import '@fontsource-variable/manrope'
import './index.css'
import App from './App.jsx'
import { trackVisit } from './api/visit'
import { watchAppActive } from './lib/appActive'
import { syncFromCloud } from './api/savedSearch'
import { syncPrefsFromCloud } from './lib/cloudPrefs'

if (window.Telegram?.WebApp) {
  window.Telegram.WebApp.ready()
  window.Telegram.WebApp.expand()
  try { window.Telegram.WebApp.requestFullscreen() } catch { /* старый Telegram без fullscreen */ }
  // Свайп вниз по странице не сворачивает приложение (10.12: задержал палец, повёл вниз —
  // мини-апп уезжал, оставалась плашка Overwatch). Прокрутка страниц работает как обычно;
  // закрыть — кнопкой Telegram. Bot API 7.7+, в старом Telegram просто не вызываем.
  try {
    if (window.Telegram.WebApp.isVersionAtLeast?.('7.7')) window.Telegram.WebApp.disableVerticalSwipes()
  } catch { /* старый Telegram */ }
}

watchAppActive()   // свёрнуто или скрыто — анимации и опросы на паузе (lib/appActive.js)
trackVisit('open')
syncFromCloud()   // сохранённый поиск с другого устройства (api/savedSearch.js)
syncPrefsFromCloud(['ow:eq:on', 'ow:eq:cfg', 'ow:ns:rules', 'ow:ns:caught'])   // инструменты и их настройки (lib/cloudPrefs.js, п.12)

// приложение запустилось — метку «перезагрузка мимо кэша» (index.html) снимаем,
// чтобы следующая выкладка тоже починилась сама
setTimeout(() => { try { sessionStorage.removeItem('ow:boot-reload') } catch { /* ничего */ } }, 5000)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
