import { Component } from 'react'

// Сбой при отрисовке любой страницы (аудит, шаг 4): вместо пустого чёрного экрана —
// понятная плашка и кнопка на главную. Без неё в Telegram это выглядело как «приложение
// сломалось», и помогал только перезапуск мини-аппа.
// 15.12.2026: приложение открыто до выкладки, а экран (Portfolio, пульт) грузится отдельным файлом —
// после выкладки старого файла на сайте уже нет, и экран падал. Такую ошибку чиним сами: одна
// перезагрузка — и приложение уже новой версии. Метка в sessionStorage — чтобы не крутиться по кругу.
const RELOADED = 'ow:chunk-reload'
const isStaleChunk = e => /dynamically imported module|Importing a module script failed|ChunkLoadError|Loading chunk|module script/i
  .test(String(e?.message || e))

export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error, info) {
    console.error('Overwatch: screen crashed', error, info?.componentStack)
    try {
      if (isStaleChunk(error) && !sessionStorage.getItem(RELOADED)) {
        sessionStorage.setItem(RELOADED, '1')
        window.location.reload()
      }
    } catch { /* без sessionStorage — остаётся плашка с кнопкой */ }
  }

  componentDidMount() {
    // загрузились нормально — метку снимаем, чтобы следующая выкладка тоже починилась сама
    setTimeout(() => { try { if (!this.state.failed) sessionStorage.removeItem(RELOADED) } catch { /* ничего */ } }, 5000)
  }

  render() {
    if (!this.state.failed) return this.props.children
    // полная перезагрузка, а не навигация: состояние, которое упало, не тащим с собой
    const home = () => window.location.assign(import.meta.env.BASE_URL)
    return (
      <div style={{
        minHeight: '100dvh', display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: 24, background: '#080808',
      }}>
        <div style={{
          maxWidth: 320, width: '100%', borderRadius: 18, padding: '22px 20px',
          background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.1)',
          display: 'flex', flexDirection: 'column', gap: 14, alignItems: 'center', textAlign: 'center',
        }}>
          <span style={{ color: '#fff', fontSize: 16, fontWeight: 700 }}>Something went wrong</span>
          <span style={{ color: 'rgba(255,255,255,0.45)', fontSize: 13 }}>
            This screen failed to load. Your gifts and data are safe.
          </span>
          <button onClick={home} style={{
            padding: '9px 22px', borderRadius: 999, fontSize: 13, fontWeight: 600,
            background: 'rgba(139,92,246,0.18)', border: '1px solid rgba(139,92,246,0.45)',
            color: '#c4b5fd', cursor: 'pointer',
          }}>Back to home</button>
        </div>
      </div>
    )
  }
}
