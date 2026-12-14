// Streaming parser kept independent of Vue so UTF-8/network boundaries can be tested.
export async function consumeAssistantStream(response, onEvent) {
  if (!response.body) throw new Error('浏览器不支持流式响应。')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let done = false
  function consume(final = false) {
    // Normalize only complete lines: a CRLF pair may straddle network chunks.
    let boundary
    while ((boundary = /\r?\n\r?\n/.exec(buffer))) {
      const block = buffer.slice(0, boundary.index)
      buffer = buffer.slice(boundary.index + boundary[0].length)
      let type = 'message'
      const data = []
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith('event:')) type = line.slice(6).trim()
        if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
      }
      if (!data.length) continue
      const payload = JSON.parse(data.join('\n'))
      if (type === 'error') throw new Error(payload.message || '助手响应中断。')
      onEvent(type, payload)
      if (type === 'done') {
        done = true
        return
      }
    }
    if (final && !done) throw new Error('回答尚未完成，连接已中断。请重试。')
  }
  try {
    while (!done) {
      const chunk = await reader.read()
      buffer += decoder.decode(chunk.value, { stream: !chunk.done })
      consume(chunk.done)
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
