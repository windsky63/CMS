const retryDelays = [500, 1000, 2000, 4000, 4000]

export function wait(delay, signal) {
  return new Promise((resolve, reject) => {
    signal?.throwIfAborted()
    const abort = () => {
      clearTimeout(timer)
      reject(signal.reason)
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', abort)
      resolve()
    }, delay)
    signal?.addEventListener('abort', abort, { once: true })
  })
}

// Retry reads only: a failed write may already have reached the server.
export async function fetchWithRetry(url, options = {}) {
  const canRetry = ['GET', 'HEAD'].includes((options.method || 'GET').toUpperCase())
  for (let attempt = 0; ; attempt += 1) {
    options.signal?.throwIfAborted()
    try {
      const response = await fetch(url, options)
      if (!canRetry || ![502, 503, 504].includes(response.status) || attempt >= retryDelays.length) return response
      await response.body?.cancel()
    } catch (error) {
      if (options.signal?.aborted || error?.name === 'AbortError' || !canRetry || attempt >= retryDelays.length) throw error
    }
    await wait(retryDelays[attempt], options.signal)
  }
}
