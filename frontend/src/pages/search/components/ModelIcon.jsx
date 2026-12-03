import { useState } from 'react'

// Иконка модели подарка — одна для карточки лота, фильтра и шторки моделей.
// icons = { sprite, sources }:
//   sprite — общая картинка коллекции (hooks/useModelSprite): есть и модель в ней → кусок из неё;
//   иначе отдельная картинка: sources(name) — GetGems, потом cdn.changes.tg.
// placeholder: пустое место того же размера, если картинки нет совсем (в списках — чтобы
// строки не прыгали); в карточке лота — ничего.
export default function ModelIcon({ name, size, icons, style, placeholder = true }) {
  const sprite = icons?.sprite
  const cell = sprite?.models?.[name]
  if (sprite && cell !== undefined && !sprite.missing.has(name)) {
    return (
      <span
        role="img"
        aria-label={name}
        style={{
          display: 'block', width: size, height: size, flexShrink: 0,
          backgroundImage: `url("${sprite.url}")`,
          backgroundSize: `${sprite.cols * size}px ${sprite.rows * size}px`,
          backgroundPosition: `-${(cell % sprite.cols) * size}px -${Math.floor(cell / sprite.cols) * size}px`,
          backgroundRepeat: 'no-repeat',
          ...style,
        }}
      />
    )
  }
  return <SingleImage name={name} size={size} sources={icons?.sources?.(name) || []} style={style} placeholder={placeholder} />
}

function SingleImage({ name, size, sources, style, placeholder }) {
  // источник не открылся — следующий; сменилась модель — снова с первого
  // (считаем при отрисовке, без эффекта)
  const first = sources[0]
  const [state, setState] = useState({ first, idx: 0 })
  const idx = state.first === first ? state.idx : 0
  const src = sources[idx]
  if (!src) return placeholder ? <div style={{ width: size, height: size, flexShrink: 0 }} /> : null
  return (
    <img
      src={src}
      alt={name}
      loading="lazy"
      onError={() => setState({ first, idx: idx + 1 })}
      style={{ width: size, height: size, objectFit: 'contain', display: 'block', flexShrink: 0, ...style }}
    />
  )
}
