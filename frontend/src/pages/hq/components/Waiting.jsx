const BOT_START = 'https://t.me/Overwatch_Gifts_bot?start=portfolio'

// чат с ботом: Telegram покажет там кнопку Start (бот ответит «Готово» и кнопкой обратно в Portfolio)
function openBotStart() {
  const tg = window.Telegram?.WebApp
  try {
    if (tg?.openTelegramLink) { tg.openTelegramLink(BOT_START); return }
  } catch { /* старый Telegram — откроем ссылкой */ }
  window.open(BOT_START, '_blank')
}

/* Portfolio, пока подарков ещё нет: ждём сервер, нет связи или человек не нажал Start в боте. */
export default function Waiting({ height, needStart, failed }) {
  if (needStart) {
    return (
      <div className="hq-load hq-start" style={{ height }}>
        <span className="hq-lb">ONE STEP LEFT</span>
        <p>Telegram shows your gifts to Overwatch only after you tap <b>Start</b> in the bot. Do it once — then come back.</p>
        <button className="hq-start-btn" onClick={openBotStart}>OPEN BOT · START</button>
      </div>
    )
  }
  return (
    <div className="hq-load" style={{ height }}>
      <span className="hq-lb">{failed ? 'CONNECTION LOST · TRY AGAIN LATER' : 'DECRYPTING…'}</span>
    </div>
  )
}
