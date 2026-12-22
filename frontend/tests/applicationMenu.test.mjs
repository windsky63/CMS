import test from 'node:test'
import assert from 'node:assert/strict'
import { moveMenuNode, placeMenuNode } from '../src/platform/applicationMenu.js'

const fixture = () => [
  { id: 'one', kind: 'group', children: [
    { id: 'a', kind: 'form', table_id: 1 },
    { id: 'sub', kind: 'group', children: [{ id: 'b', kind: 'form', table_id: 2 }] },
  ] },
  { id: 'two', kind: 'group', children: [] },
  { id: 'chart', kind: 'dashboard' },
]

test('reorder siblings without changing the original menu', () => {
  const original = fixture()
  const next = moveMenuNode(original, 'sub', 'a', 'before')
  assert.deepEqual(next[0].children.map(node => node.id), ['sub', 'a'])
  assert.deepEqual(original[0].children.map(node => node.id), ['a', 'sub'])
  assert.equal(next[0].children[0].children[0].table_id, 2)
})

test('move a subtree into another group, then back to the root', () => {
  const next = moveMenuNode(fixture(), 'sub', 'two', 'inside')
  assert.equal(next[1].children[0].children[0].id, 'b')
  const root = moveMenuNode(next, 'sub', 'chart', 'after')
  assert.deepEqual(root.map(node => node.id), ['one', 'two', 'chart', 'sub'])
  assert.deepEqual(root[1].children, [])
})

test('move a dashboard into a group and preserve its type', () => {
  const next = moveMenuNode(fixture(), 'chart', 'sub', 'inside')
  assert.equal(next[0].children[1].children[1].kind, 'dashboard')
})

test('reject cycles, self drops, missing nodes, and no-op moves', () => {
  assert.throws(() => moveMenuNode(fixture(), 'one', 'sub', 'inside'), /子层级/)
  assert.throws(() => moveMenuNode(fixture(), 'one', 'b', 'before'), /子层级/)
  assert.equal(moveMenuNode(fixture(), 'one', 'one', 'inside'), null)
  assert.equal(moveMenuNode(fixture(), 'missing', 'one', 'before'), null)
  assert.equal(moveMenuNode(fixture(), 'one', 'two', 'before'), null)
})

test('reject moves beyond the server depth limit', () => {
  let group = { id: 'deep', kind: 'group', children: [] }
  for (let i = 0; i < 7; i++) group = { id: `g${i}`, kind: 'group', children: [group] }
  assert.throws(() => moveMenuNode([group, { id: 'extra', kind: 'group', children: [] }], 'extra', 'deep', 'inside'), /八层/)
})

test('new leaves follow sibling leaves before subgroups; new groups append last', () => {
  for (const kind of ['form', 'group', 'dashboard']) {
    const next = placeMenuNode(fixture(), {id:'new',kind,...(kind==='group'?{children:[]}:{})}, 'one')
    assert.deepEqual(next.map(node => node.id), ['one','two','chart'])
    assert.deepEqual(next[0].children.map(item=>item.id),kind==='group'?['a','sub','new']:['a','new','sub'])
  }
})

test('dropping a leaf inside a parent places it before child groups', () => {
  const next = moveMenuNode(fixture(), 'chart', 'one', 'inside')
  assert.deepEqual(next[0].children.map(item=>item.id), ['a','chart','sub'])
})

test('editing names preserves order; changing parents appends to that parent', () => {
  const original = fixture()
  const renamed = placeMenuNode(original, {...original[0].children[0],name:'renamed'}, 'one')
  assert.deepEqual(renamed[0].children.map(node => node.id), ['a','sub'])
  const moved = placeMenuNode(renamed, renamed[0].children[0], 'two')
  assert.deepEqual(moved[0].children.map(node => node.id), ['sub'])
  assert.equal(moved[1].children[0].name, 'renamed')
  assert.throws(() => placeMenuNode(original, {id:'new',kind:'form'}, 'missing'), /目标分组不存在/)
})
