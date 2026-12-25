import { expect, test } from 'vitest'
import { loginOf } from './login'

test('login for the header: username, then the name in latin letters, then ow', () => {
  expect(loginOf({ username: 'Some_User' })).toBe('some_user')
  expect(loginOf({ first_name: 'Anna K.' })).toBe('annak')
  expect(loginOf({ first_name: 'Олег' })).toBe('ow')
  expect(loginOf(null)).toBe('ow')
  expect(loginOf({ username: 'a'.repeat(32) })).toHaveLength(16)
})
