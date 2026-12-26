import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import Emblem from './Emblem'
import useBackButton from '../../hooks/useBackButton'
import { POPUP } from '../../lib/backStack'

// Подтверждение «удалить слежку?» (12.12.2026, по красному крестику в строке слежки) — в стиле
// Overwatch: срезанные углы, фирменный фиолетовый, Chakra Petch капсом, консольная строка
// JetBrains Mono; эмблема и цвет инструмента — видно, что именно удаляешь.
// Окно — поверх всего (в body): экраны Equipment и Portfolio сами двигаются анимацией.
// Тап мимо окна или «Keep watching» — ничего не удаляем.

const WATCH = { title: 'Stop this overwatch?', keep: 'Keep watching',
  note: 'It stops watching and leaves your list. You can set it up again any time.' }

export default function ConfirmDelete({ tool, collection, onConfirm, onCancel, text = WATCH, icon }) {
  useEffect(() => {
    const esc = e => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [onCancel])
  useBackButton(onCancel, POPUP)

  return createPortal(
    <div className="ow-confirm" role="dialog" aria-modal="true" aria-labelledby="ow-confirm-t" style={{ '--c': tool.color }}>
      <button className="ow-confirm-bg" aria-label="Cancel" onClick={onCancel} />
      <div className="ow-confirm-box">
        <span className="cmd"><i>&gt;</i> stop {tool.short.toLowerCase()} · {collection.toLowerCase()}</span>
        <div className="head">
          <span className="ic">{icon || <Emblem t={tool} size={30} />}</span>
          <span>
            <b id="ow-confirm-t">{text.title}</b>
            <small>{tool.name} · {collection}</small>
          </span>
        </div>
        <p>{text.note}</p>
        <div className="btns">
          <button onClick={onCancel}>{text.keep}</button>
          <button className="del" onClick={onConfirm}>Delete</button>
        </div>
      </div>
    </div>,
    document.body,
  )
}
