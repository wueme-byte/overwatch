// Картинки моделей коллекции: общая картинка (sprite), а пока её нет — по одной.
// Источники по порядку: иконка GetGems; если её нет (у новых крафтовых моделей GetGems
// отдаёт 403) — картинка модели с cdn.changes.tg (папка — имя подарка в единственном
// числе, «Myth Mask», берём из имени лота). Общее для Search и настроек Under model (13.12).
export function makeModelIcons(address, giftBase, sprite) {
  const gg = name => address && name
    ? `https://ddejfvww7sqtk.cloudfront.net/images/attrs/${address}/${btoa(unescape(encodeURIComponent(name)))}.webp`
    : null
  const changes = name => giftBase && name
    ? `https://cdn.changes.tg/gifts/models/${encodeURIComponent(giftBase)}/png/${encodeURIComponent(name)}.png`
    : null
  return { sprite, sources: name => [gg(name), changes(name)].filter(Boolean) }
}
