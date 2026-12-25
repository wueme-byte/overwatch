import { describe, expect, it } from 'vitest'
import { LANGS } from '../toolInfo'
import { permitText, pieces } from './permitText'

describe('permitText', () => {
  const en = permitText('en', true)
  it.each(LANGS.map(l => l.id))('%s: всё переведено, названия подставляются', lang => {
    for (const iphone of [true, false]) {
      const t = permitText(lang, iphone)
      expect(Object.keys(t).sort()).toEqual(Object.keys(en).sort())
      expect(t.names.rights).toHaveLength(5)
      for (const v of Object.values(t).filter(x => typeof x === 'string')) {
        expect(v).toBeTruthy()
        for (const p of pieces(v, t.names)) expect(typeof p === 'string' ? !p.includes('{') : p.name).toBeTruthy()
      }
      expect(t.way).toContain('{c}')
    }
  })
})
