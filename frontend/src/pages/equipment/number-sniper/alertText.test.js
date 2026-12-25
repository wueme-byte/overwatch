import { describe, expect, it } from 'vitest'
import { LANGS } from '../toolInfo'
import { ALERT_TEXT, about, fill } from './alertText'

describe('ALERT', () => {
  it.each(LANGS.map(l => l.id))('%s: переведено всё, подставляется всё', lang => {
    expect(Object.keys(ALERT_TEXT[lang])).toEqual(Object.keys(ALERT_TEXT.en))
    for (const [key, v] of Object.entries(ALERT_TEXT[lang])) {
      expect(v.match(/\{\w\}/g)?.sort()).toEqual(ALERT_TEXT.en[key].match(/\{\w\}/g)?.sort())
      expect(fill(v, { n: 5, g: 'Vice Cream', k: 2 })).not.toContain('{')
    }
  })
  it('время словами', () => {
    expect(about(13, 14 / 39600, 'ru')).toBe('11 часов')
    expect(about(1, 1, 'en')).toBe('1 minute')
    expect(about(5, 0, 'en')).toBeNull()
  })
})
