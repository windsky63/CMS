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

import { coloredMenuIcons, selectableMenuIcons, canonicalMenuIcon } from '../src/platform/coloredMenuIcons.js'

test('icon pickers offer unique drawings and preserve all saved aliases', () => {
  const drawings = Object.values(selectableMenuIcons)
  assert.equal(new Set(drawings).size, drawings.length)
  assert.ok(drawings.length < Object.keys(coloredMenuIcons).length)
  for (const [name, svg] of Object.entries(coloredMenuIcons)) {
    assert.equal(selectableMenuIcons[canonicalMenuIcon(name)], svg, name)
  }
  assert.equal(canonicalMenuIcon('purchase'), canonicalMenuIcon('cart'))
})
