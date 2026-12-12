import { useEffect } from 'react'
import { createPortal } from 'react-dom'

// Подтверждение «удалить слежку?» (12.12.2026, по красному крестику в строке слежки).
// Окно — поверх всего (в body): экраны Equipment и Portfolio сами двигаются анимацией.
// Тап мимо окна или «Keep» — ничего не удаляем.

export default function ConfirmDelete({ title, onConfirm, onCancel }) {
  useEffect(() => {
    const esc = e => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [onCancel])

  return createPortal(
    <div className="eq-confirm" role="dialog" aria-modal="true" aria-labelledby="eq-confirm-t">
      <button className="eq-confirm-bg" aria-label="Cancel" onClick={onCancel} />
      <div className="eq-confirm-box">
        <b id="eq-confirm-t">Stop this overwatch?</b>
        <span>{title} stops watching and leaves your list. You can set it up again any time.</span>
        <div className="eq-confirm-btns">
          <button onClick={onCancel}>Keep</button>
          <button className="del" onClick={onConfirm}>Delete</button>
        </div>
      </div>
    </div>,
    document.body,
  )
}
