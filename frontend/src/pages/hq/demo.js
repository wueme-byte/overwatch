// ТОЛЬКО ДЛЯ РАЗРАБОТКИ: выдуманный инвентарь, чтобы посмотреть штаб на большой коллекции.
// Открыть: /hq?dev&demo=50. В сборку для пользователей не попадает (api/hq.js, import.meta.env.DEV).
// Картинки — настоящие подарки с Fragment, цены и количество — выдуманные.

// [название, коллекция, slug, цена по флору фона (TON)]
const KINDS = [
  ['Plush Pepe', 'Plush Pepes', 'PlushPepe', 2900],
  ['Durov’s Cap', 'Durov’s Caps', 'DurovsCap', 620],
  ['Swiss Watch', 'Swiss Watches', 'SwissWatch', 48],
  ['Signet Ring', 'Signet Rings', 'SignetRing', 41],
  ['Loot Bag', 'Loot Bags', 'LootBag', 18],
  ['Vintage Cigar', 'Vintage Cigars', 'VintageCigar', 24],
  ['Toy Bear', 'Toy Bears', 'ToyBear', 16],
  ['Fresh Socks', 'Fresh Socks', 'FreshSocks', 6.9],
  ['Homemade Cake', 'Homemade Cakes', 'HomemadeCake', 7.2],
  ['Lol Pop', 'Lol Pops', 'LolPop', 3.4],
  ['Desk Calendar', 'Desk Calendars', 'DeskCalendar', 3.1],
  ['Jelly Bunny', 'Jelly Bunnies', 'JellyBunny', 4.6],
  ['B-Day Candle', 'B-Day Candles', 'BDayCandle', 3.2],
  ['Vice Cream', 'Vice Creams', 'ViceCream', 6.8],
  // ещё коллекции — чтобы на больших примерах (demo=300) их было больше 24 и появился «+N»
  ['Spy Agaric', 'Spy Agarics', 'SpyAgaric', 4],
  ['Witch Hat', 'Witch Hats', 'WitchHat', 3.5],
  ['Hex Pot', 'Hex Pots', 'HexPot', 3.2],
  ['Evil Eye', 'Evil Eyes', 'EvilEye', 4.1],
  ['Sharp Tongue', 'Sharp Tongues', 'SharpTongue', 22],
  ['Trapped Heart', 'Trapped Hearts', 'TrappedHeart', 9],
  ['Skull Flower', 'Skull Flowers', 'SkullFlower', 8],
  ['Scared Cat', 'Scared Cats', 'ScaredCat', 30],
  ['Crystal Ball', 'Crystal Balls', 'CrystalBall', 7],
  ['Mad Pumpkin', 'Mad Pumpkins', 'MadPumpkin', 12],
  ['Hypno Lollipop', 'Hypno Lollipops', 'HypnoLollipop', 3.6],
  ['Kissed Frog', 'Kissed Frogs', 'KissedFrog', 25],
  ['Electric Skull', 'Electric Skulls', 'ElectricSkull', 20],
  ['Eternal Rose', 'Eternal Roses', 'EternalRose', 14],
  ['Berry Box', 'Berry Boxs', 'BerryBox', 5],
  ['Love Candle', 'Love Candles', 'LoveCandle', 6],
  ['Love Potion', 'Love Potions', 'LovePotion', 7.5],
  ['Record Player', 'Record Players', 'RecordPlayer', 8],
  ['Diamond Ring', 'Diamond Rings', 'DiamondRing', 15],
  ['Neko Helmet', 'Neko Helmets', 'NekoHelmet', 28],
  ['Mini Oscar', 'Mini Oscars', 'MiniOscar', 60],
  ['Perfume Bottle', 'Perfume Bottles', 'PerfumeBottle', 55],
  ['Magic Potion', 'Magic Potions', 'MagicPotion', 45],
  ['Precious Peach', 'Precious Peachs', 'PreciousPeach', 230],
  ['Astral Shard', 'Astral Shards', 'AstralShard', 90],
  ['Ion Gem', 'Ion Gems', 'IonGem', 70],
  ['Genie Lamp', 'Genie Lamps', 'GenieLamp', 40],
  ['Top Hat', 'Top Hats', 'TopHat', 12],
  ['Star Notepad', 'Star Notepads', 'StarNotepad', 3.5],
  ['Jester Hat', 'Jester Hats', 'JesterHat', 3.3],
  ['Snow Globe', 'Snow Globes', 'SnowGlobe', 4.5],
  ['Sakura Flower', 'Sakura Flowers', 'SakuraFlower', 5],
  ['Hanging Star', 'Hanging Stars', 'HangingStar', 4.4],
  ['Bunny Muffin', 'Bunny Muffins', 'BunnyMuffin', 4],
  ['Party Sparkler', 'Party Sparklers', 'PartySparkler', 3],
  ['Ginger Cookie', 'Ginger Cookies', 'GingerCookie', 3.2],
  ['Winter Wreath', 'Winter Wreaths', 'WinterWreath', 3.4],
  ['Snow Mittens', 'Snow Mittenss', 'SnowMittens', 3.9],
  ['Santa Hat', 'Santa Hats', 'SantaHat', 3.6],
  ['Spiced Wine', 'Spiced Wines', 'SpicedWine', 3.1],
  ['Jingle Bells', 'Jingle Bellss', 'JingleBells', 3.3],
  ['Cookie Heart', 'Cookie Hearts', 'CookieHeart', 3],
  ['Tama Gadget', 'Tama Gadgets', 'TamaGadget', 3.2],
  ['Lunar Snake', 'Lunar Snakes', 'LunarSnake', 2.8],
  ['Pet Snake', 'Pet Snakes', 'PetSnake', 3.4],
  ['Snake Box', 'Snake Boxs', 'SnakeBox', 3],
  ['Easter Egg', 'Easter Eggs', 'EasterEgg', 3.5],
  ['Restless Jar', 'Restless Jars', 'RestlessJar', 3.1],
  ['Light Sword', 'Light Swords', 'LightSword', 3.6],
  ['Swag Bag', 'Swag Bags', 'SwagBag', 3.4],
]
const BACKDROPS = [['Black', '#363738', 4], ['Onyx Black', '#4d5155', 2.2], ['Gunmetal', '#4c5d63', 1.4],
  ['Electric Purple', '#ca70c6', 1.3], ['Emerald', '#78c585', 1.2], ['Sapphire', '#58a3c8', 1.1], ['Pure Gold', '#ccab72', 1.6]]

// одинаковое случайное при каждом открытии — чтобы вид не прыгал
function rng(seed) {
  return () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646 }
}

export function demoHq(n = 50) {
  const r = rng(42)
  const gifts = []
  // пачка одинаковых: 5 Fresh Socks на Black — чтобы увидеть «×5»
  for (let i = 0; i < Math.min(5, n); i++) gifts.push([7, 0])
  while (gifts.length < n) {
    const k = Math.floor((r() ** 1.6) * KINDS.length)          // дешёвых — больше
    gifts.push([KINDS.length - 1 - k, Math.floor(r() * BACKDROPS.length)])
  }
  const list = gifts.map(([k, b], i) => {
    const [title, collection, slug, base] = KINDS[k]
    const [backdrop, center, mult] = BACKDROPS[b]
    const number = 1 + Math.floor(r() * 1200) + i   // до ~1250: такие номера есть во всех этих коллекциях
    // как на сервере: дороже только Black, остальные фоны — по обычному флору
    const black = backdrop === 'Black'
    const price = +(base * (black ? mult : 1) * (0.9 + r() * 0.3)).toFixed(2)
    return {
      slug: `${slug}-${number}`, title, number, model: null, backdrop, center, edge: '#0e0f0f',
      image: `https://nft.fragment.com/gift/${slug.toLowerCase()}-${number}.medium.jpg`,
      collection, floor_ton: price, price_by: black ? 'black' : 'floor', collection_floor: base, model_floor: base * 1.1,
    }
  }).sort((a, b) => b.floor_ton - a.floor_ton)

  const now = Math.floor(Date.now() / 1000 / 3600) * 3600
  const series = {}
  for (const [, collection, , base] of KINDS) {
    let v = base * (0.85 + r() * 0.2)
    series[collection] = Array.from({ length: 56 }, (_, i) => {
      v *= 1 + (r() - 0.47) * 0.04
      return [now - (55 - i) * 3 * 3600, +v.toFixed(3)]
    })
  }
  const total = +list.reduce((s, g) => s + g.floor_ton, 0).toFixed(2)
  return { gifts: list, regular: 120, total_ton: total, change: { pct: -3.4, days: 7 }, series, ton_usd: 0.79 }   // курс как настоящий на 09.12.2026
}
