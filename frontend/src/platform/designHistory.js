import { onMounted, onUnmounted } from 'vue'

// Only consecutive typing in the same control shares an undo step.
export function editGroup() {
  let previous, time
  return {
    reset() { previous = null },
    begin(target, now) {
      const merge = target && target === previous && now - time < 600
      previous = target
      time = now
      return !merge
    },
  }
}

export function useEditGroup() {
  const group = editGroup()
  let typing, timer
  function reset() {
    clearTimeout(timer)
    typing = null
    group.reset()
  }
  function input({ target }) {
    if (!target.matches?.('textarea,input:not([type]),input[type=text],input[type=search],[contenteditable=true]')) return
    typing = target
    clearTimeout(timer)
    timer = setTimeout(() => { typing = null }, 0)
  }
  onMounted(() => {
    document.addEventListener('input', input, true)
    document.addEventListener('focusout', reset, true)
  })
  onUnmounted(() => {
    document.removeEventListener('input', input, true)
    document.removeEventListener('focusout', reset, true)
    reset()
  })
  return { reset, begin: () => group.begin(typing, performance.now()) }
}
