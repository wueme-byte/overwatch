import { describe, it, expect } from 'vitest'
import { notify, onNotify } from './notify'

describe('notify', () => {
  it('передаёт текст подписчикам и отписывает', () => {
    const got = []
    const off = onNotify(t => got.push(t))
    notify('a')
    off()
    notify('b')
    expect(got).toEqual(['a'])
  })
})
