import telegramLogo from '../../../assets/markets/telegram.svg'
import frog from '../../../assets/markets/portals-frog.webp'
import santa from '../../../assets/markets/mrkt-santa.webp'
import garland from '../../../assets/markets/mrkt-garland.jpg'
import snow from '../../../assets/markets/mrkt-snow.jpg'

/* Рисунок карты маркета в окне SELL (14.12.2026). Каждая карта — маленькая сцена из слоёв:
   фон внутри рамки (.hqt-scene) и герой, который выходит за верхний край карты (.hqt-hero).
     Telegram — небо с облаками, белый самолётик вылетает из карты, за ним след;
     Portals  — сцена в луче прожектора, их лягушка в смокинге, в глазах вспыхивают звёзды;
     MRKT     — зимний вечер: гирлянда мигает, идёт снег, сугробы, логотип в шапке Санты.
   Картинки Portals и MRKT — из их собственных баннеров (вырезаны из фона). */

const BULBS = [[5, 79], [22, 71], [40, 55], [53, 35], [68, 36], [85, 21]]   // лампочки гирлянды, % кадра

export default function MarketArt({ id }) {
  if (id === 'Telegram') return <>
    <span className="hqt-scene"><i className="hqt-cloud a" /><i className="hqt-cloud b" /><i className="hqt-cloud c" /></span>
    <span className="hqt-hero"><i className="hqt-trail" /><img src={telegramLogo} alt="" /></span>
  </>
  if (id === 'Portals') return <>
    <span className="hqt-scene"><i className="hqt-beam" /><i className="hqt-dust" /></span>
    <span className="hqt-hero"><img src={frog} alt="" /><i className="hqt-spark l" /><i className="hqt-spark r" /></span>
  </>
  if (id === 'MRKT') return <>
    <span className="hqt-scene">
      <span className="hqt-garland" style={{ backgroundImage: `url(${garland})` }}>
        {BULBS.map(([x, y], i) => <i key={i} style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${i * 0.37}s` }} />)}
      </span>
      <i className="hqt-snowfall" />
      <i className="hqt-drifts" style={{ backgroundImage: `url(${snow})` }} />
    </span>
    <span className="hqt-hero"><img src={santa} alt="" /></span>
  </>
  return null
}
