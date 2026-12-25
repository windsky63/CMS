// Share only unfinished reads. Each caller owns its cancellation and result.
export function createPendingReads() {
  const pending = new Map()
  const aborted = () => new DOMException('The operation was aborted.', 'AbortError')

  function settle(key, entry, ok, value) {
    if (pending.get(key) === entry) pending.delete(key)
    for (const caller of entry.callers) {
      caller.cleanup()
      if (ok) {
        try { caller.resolve(structuredClone(value)) }
        catch (error) { caller.reject(error) }
      } else caller.reject(value)
    }
    entry.callers.clear()
  }

  function read(key, load, signal) {
    if (signal?.aborted) return Promise.reject(signal.reason ?? aborted())
    let entry = pending.get(key)
    if (!entry) {
      entry = { controller: new AbortController(), callers: new Set() }
      pending.set(key, entry)
      const current = entry
      Promise.resolve().then(() => {
        current.controller.signal.throwIfAborted()
        return load(current.controller.signal)
      }).then(value => settle(key, current, true, value), error => settle(key, current, false, error))
    }
    return new Promise((resolve, reject) => {
      const caller = { resolve, reject, cleanup: () => signal?.removeEventListener('abort', cancel) }
      const cancel = () => {
        caller.cleanup()
        entry.callers.delete(caller)
        reject(signal.reason ?? aborted())
        if (!entry.callers.size) {
          if (pending.get(key) === entry) pending.delete(key)
          entry.controller.abort()
        }
      }
      entry.callers.add(caller)
      signal?.addEventListener('abort', cancel, { once: true })
    })
  }

  function clear() {
    for (const [key, entry] of [...pending]) {
      entry.controller.abort()
      settle(key, entry, false, aborted())
    }
  }
  return { read, clear }
}
