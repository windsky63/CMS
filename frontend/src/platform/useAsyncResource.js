import { getCurrentScope, onScopeDispose, ref } from 'vue'

// Each instance owns a single read stream. Mutations must never be retried here.
export function useAsyncResource({ loading = ref(false), error = ref(''), message = e => e.message } = {}) {
  let active, last
  function cancel() {
    active?.abort()
    active = null
    loading.value = false
  }
  async function run(read, accept, { signal, failure } = {}) {
    if (signal?.aborted) return
    cancel()
    last = () => run(read, accept, { signal, failure })
    const controller = active = new AbortController()
    const abort = () => { if (active === controller) cancel() }
    signal?.addEventListener('abort', abort, { once:true })
    loading.value = true
    error.value = ''
    try {
      const value = await read(controller.signal)
      if (active === controller) return await accept(value, controller.signal)
    } catch (cause) {
      if (active !== controller || cause?.name === 'AbortError') return
      error.value = message(cause)
      failure?.(cause)
    } finally {
      signal?.removeEventListener('abort', abort)
      if (active === controller) {
        active = null
        loading.value = false
      }
    }
  }
  if (getCurrentScope()) onScopeDispose(cancel)
  return { run, cancel, loading, error, retry: () => last?.() }
}
