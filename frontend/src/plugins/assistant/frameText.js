// Emit at most once per paint. Always drain the last chunk on completion or error.
export function frameText(write) {
  let frame = null, buffer = ''
  function clear() {
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
    buffer = ''
  }
  function flush() {
    const text = buffer
    clear()
    if (text) write(text)
  }
  return {
    append(text) {
      buffer += text
      if (frame === null) frame = requestAnimationFrame(flush)
    },
    clear, flush,
  }
}
