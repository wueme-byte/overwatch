// Общее для экранов «подключи бота» и «разреши улучшение»: кнопка в настройки Telegram и список прав с галочками.

/** Прямо на экран профиля (на Android — в настройки). target=_blank: так ссылку tg:// пропускают оба приложения. */
export const OpenSettings = ({ children, onClick }) => (
  <a className="ns-cta ns-open" href="tg://settings/edit" target="_blank" rel="noreferrer" onClick={onClick}>{children}</a>
)

/** Раздел «Подарки и звёзды», как он выглядит в Telegram: нужные пункты с галочкой. need — номера пунктов. */
export function Rights({ names, need, leave }) {
  return (
    <figure className="ns-rights">
      <div className="ns-rights-top"><b>{names.g}</b><em>{need.length}/5</em><i className="ns-off" aria-hidden="true">✕</i></div>
      <ul>
        {names.rights.map((name, i) => (
          <li key={i} className={need.includes(i) ? 'on' : ''}>
            <i aria-hidden="true">{need.includes(i) && <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}</i>
            <span>{name}</span>
          </li>
        ))}
      </ul>
      <figcaption>{leave}</figcaption>
    </figure>
  )
}
