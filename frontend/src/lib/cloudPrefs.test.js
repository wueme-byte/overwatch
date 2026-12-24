import { describe, it, expect, beforeEach, vi } from 'vitest'
import { loadPref, savePref, syncPrefsFromCloud } from './cloudPrefs'

vi.mock('../api/visit', () => ({ trackVisit: vi.fn() }))
import { trackVisit } from '../api/visit'

function memStorage() {
  const m = new Map()
  return { getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)) }
}

describe('cloudPrefs', () => {
  let cloudData
  beforeEach(() => {
    globalThis.localStorage = memStorage()
    cloudData = new Map()
    globalThis.window = { Telegram: { WebApp: {
      isVersionAtLeast: () => true,
      CloudStorage: {
        setItem: (k, v) => cloudData.set(k, v),
        getItem: (k, cb) => cb(null, cloudData.get(k) ?? ''),
      },
    } } }
  })

  it('сохраняет локально и в облако (ключ без двоеточий)', () => {
    savePref('ow:eq:cfg', { model: { under: '20%' } })
    expect(loadPref('ow:eq:cfg', {})).toEqual({ model: { under: '20%' } })
    expect(JSON.parse(cloudData.get('ow_eq_cfg')).v).toEqual({ model: { under: '20%' } })
  })

  it('не влезло в облако — остаётся здесь, а сервер узнаёт (один раз)', () => {
    savePref('ow:eq:cfg', 'x'.repeat(5000))
    savePref('ow:eq:cfg', 'y'.repeat(5000))
    expect(cloudData.size).toBe(0)
    expect(loadPref('ow:eq:cfg', '')).toHaveLength(5000)
    expect(trackVisit.mock.calls).toEqual([['trouble', 'cloud_full']])
  })

  it('облачная копия новее — переезжает на это устройство', () => {
    cloudData.set('ow_eq_on', JSON.stringify({ t: Date.now() + 1000, v: ['rares'] }))
    syncPrefsFromCloud(['ow:eq:on'])
    expect(loadPref('ow:eq:on', [])).toEqual(['rares'])
  })

  it('своя копия новее — облачная её не затирает', () => {
    savePref('ow:eq:on', ['model'])
    cloudData.set('ow_eq_on', JSON.stringify({ t: 1, v: ['rares'] }))
    syncPrefsFromCloud(['ow:eq:on'])
    expect(loadPref('ow:eq:on', [])).toEqual(['model'])
  })
})
