import { describe, expect, it } from 'vitest'
import { formOfWatch } from './watchForm'
import { watchLine } from './watchLine'

// 27.12.2026: Under model умеет сравнивать по фону; поставленные раньше слежки остаются «по модели»
describe('Under model: по модели или по фону', () => {
  const w = { tool: 'model', collection: 'Jelly Bunnies', models: [], backdrops: ['Sapphire'], markets: ['MRKT'], params: { under: 20, by: 'backdrop' } }
  it('правка открывается с тем же фоном', () => {
    expect(formOfWatch(w)).toMatchObject({ by: 'backdrop', backdrops: ['Sapphire'], under: '20%' })
    expect(watchLine(w)).toBe('Sapphire · 20%+ under others on it')
  })
  it('старая слежка — как раньше', () => {
    const old = { ...w, models: ['Night Owl'], backdrops: [], params: { under: 10 } }
    expect(formOfWatch(old)).toMatchObject({ by: 'model', models: ['Night Owl'] })
    expect(watchLine(old)).toBe('Night Owl · 10%+ under its model floor')
  })
})
