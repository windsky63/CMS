import { onBeforeUnmount, onMounted } from 'vue'

const refreshHandlers = []

export function useMobilePullToRefresh(handler) {
  onMounted(() => {
    refreshHandlers.push(handler)
  })

  onBeforeUnmount(() => {
    const index = refreshHandlers.lastIndexOf(handler)
    if (index >= 0) refreshHandlers.splice(index, 1)
  })
}

export async function triggerMobilePullToRefresh() {
  const handler = refreshHandlers.at(-1)
  if (!handler) return false
  await handler()
  return true
}
