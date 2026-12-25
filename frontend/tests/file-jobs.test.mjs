import test from 'node:test'
import assert from 'node:assert/strict'
import { reconcileUnits } from '../src/platform/files/fileJobState.js'

test('file reordering retains the matching source unit and new files use the default', () => {
  const a = { name: 'A.idf' }, b = { name: 'B.idf' }, replacement = { name: 'C.idf' }
  assert.deepEqual(reconcileUnits([b, replacement, a], [a, b], ['U1', 'U2']), ['U2', '未指定单元', 'U1'])
  assert.deepEqual(reconcileUnits([{ name: 'A.idf' }], [a], ['U1']), ['未指定单元'])
})
