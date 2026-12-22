import test from 'node:test'
import assert from 'node:assert/strict'
import { moveApplication } from '../src/platform/applicationOrder.js'

test('dragging moves one application and preserves the others', () => {
  const apps = [{ id: 1 }, { id: 2 }, { id: 3 }]
  assert.deepEqual(moveApplication(apps, 1, 3).map(app => app.id), [2, 3, 1])
  assert.deepEqual(moveApplication(apps, 3, 1).map(app => app.id), [3, 1, 2])
  assert.deepEqual(apps.map(app => app.id), [1, 2, 3])
  assert.deepEqual(moveApplication(apps, 9, 1), apps)
})
