import { Component } from 'react'

// Сбой при отрисовке любой страницы (аудит, шаг 4): вместо пустого чёрного экрана —
// понятная плашка и кнопка на главную. Без неё в Telegram это выглядело как «приложение
// сломалось», и помогал только перезапуск мини-аппа.
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error, info) {
    console.error('Overwatch: screen crashed', error, info?.componentStack)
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
