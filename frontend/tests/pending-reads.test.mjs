import test from 'node:test'
import assert from 'node:assert/strict'
import { createPendingReads } from '../src/api/pendingReads.js'

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

test('concurrent account readers share one request and receive independent data', async () => {
  const pool = createPendingReads(), source = deferred()
  let calls = 0
  const load = () => { calls++; return source.promise }
  const first = pool.read('app:1', load), second = pool.read('app:1', load)
  await Promise.resolve()
  assert.equal(calls, 1)
  source.resolve({ permissions: ['form.view'] })
  const [a, b] = await Promise.all([first, second])
  a.permissions.push('form.design')
  assert.deepEqual(b.permissions, ['form.view'])
})

test('completed reads are released so later calls fetch current permissions', async () => {
  const pool = createPendingReads()
  let calls = 0
  const load = async () => ({ revision: ++calls })
  assert.equal((await pool.read('app:1', load)).revision, 1)
  assert.equal((await pool.read('app:1', load)).revision, 2)
})

test('different application and account scopes do not share results', async () => {
  const pool = createPendingReads()
  const values = await Promise.all(['account', 'app:1', 'app:2'].map(key => pool.read(key, async () => key)))
  assert.deepEqual(values, ['account', 'app:1', 'app:2'])
})

test('one cancelled reader does not abort the other reader', async () => {
  const pool = createPendingReads(), source = deferred(), controller = new AbortController()
  let sourceSignal
  const load = signal => { sourceSignal = signal; return source.promise }
  const first = pool.read('app:1', load, controller.signal), second = pool.read('app:1', load)
  await Promise.resolve()
  const cancelled = assert.rejects(first, { name: 'AbortError' })
  controller.abort()
  await cancelled
  assert.equal(sourceSignal.aborted, false)
  source.resolve({ permissions: [] })
  assert.deepEqual(await second, { permissions: [] })
})

test('the underlying request is aborted when every reader cancels', async () => {
  const pool = createPendingReads(), source = deferred()
  const a = new AbortController(), b = new AbortController()
  let sourceSignal
  const load = signal => { sourceSignal = signal; return source.promise }
  const first = pool.read('app:1', load, a.signal), second = pool.read('app:1', load, b.signal)
  const stopped = Promise.all([assert.rejects(first, { name: 'AbortError' }), assert.rejects(second, { name: 'AbortError' })])
  await Promise.resolve()
  a.abort(); b.abort()
  await stopped
  assert.equal(sourceSignal.aborted, true)
  assert.equal(await pool.read('app:1', async () => 'new'), 'new')
  source.resolve('old')
})

test('an already aborted reader does not start a request', async () => {
  const pool = createPendingReads(), controller = new AbortController()
  controller.abort()
  await assert.rejects(pool.read('app:1', () => { throw Error('must not load') }, controller.signal), { name: 'AbortError' })
})

test('immediate cancellation prevents the queued fetch from starting', async () => {
  const pool = createPendingReads(), controller = new AbortController()
  let calls = 0
  const result = pool.read('app:1', async () => { calls++; return 'old' }, controller.signal)
  const stopped = assert.rejects(result, { name: 'AbortError' })
  controller.abort()
  await stopped
  assert.equal(calls, 0)
})

test('a failed request rejects its readers and permits a fresh retry', async () => {
  const pool = createPendingReads(), source = deferred()
  const first = pool.read('app:1', () => source.promise), second = pool.read('app:1', () => source.promise)
  const failed = Promise.all([assert.rejects(first, /offline/), assert.rejects(second, /offline/)])
  source.reject(Error('offline'))
  await failed
  assert.equal(await pool.read('app:1', async () => 'recovered'), 'recovered')
})

test('logout or preview changes discard pending data without disrupting replacement requests', async () => {
  const pool = createPendingReads(), old = deferred(), fresh = deferred()
  let calls = 0, oldSignal
  const first = pool.read('app:1', signal => { calls++; oldSignal = signal; return old.promise })
  const stopped = assert.rejects(first, { name: 'AbortError' })
  await Promise.resolve()
  pool.clear()
  await stopped
  assert.equal(oldSignal.aborted, true)
  const second = pool.read('app:1', () => { calls++; return fresh.promise })
  old.resolve({ permissions: ['old'] })
  await Promise.resolve(); await Promise.resolve()
  const third = pool.read('app:1', () => { throw Error('must share the fresh request') })
  fresh.resolve({ permissions: ['new'] })
  assert.deepEqual(await Promise.all([second, third]), [{ permissions: ['new'] }, { permissions: ['new'] }])
  assert.equal(calls, 2)
})
