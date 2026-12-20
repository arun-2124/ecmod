import test from 'node:test'
import assert from 'node:assert/strict'
import { loadTrials, storeTrial, clearTrials, csv } from './trial-store.ts'

const row = {
  id: 'abc12345-1234-4321-8765-abcdef123456', mode: 'Fixed', source: 'Demo',
  duration: 200, valid: 2, rejected: 1, blocks: 0, accidental: 1,
  attempts: 2, missed: 0, success: 1, delay: 20
}
const data = new Map()
Object.defineProperty(globalThis, 'localStorage', {value: {
  getItem: key => data.get(key), setItem: (key, value) => data.set(key, value),
  removeItem: key => data.delete(key)
}})

test('save once and erase locally', () => {
  storeTrial(row)
  storeTrial(row)
  assert.deepEqual(loadTrials(), [row])
  clearTrials()
  assert.deepEqual(loadTrials(), [])
})
test('exclude malformed records from storage and CSV', () => {
  for (const fields of [{id: '=1+2'}, {name: 'extra'}, {missed: 3}, {source: '+1'}, {delay: -1}]) {
    const bad = {...row, ...fields}
    assert.throws(() => storeTrial(bad))
    assert.equal(csv([row, bad]), csv([row]))
  }
})
