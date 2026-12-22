export function shouldPrefetchRows(loaded, scrollTop, chunkSize = 300, rowHeight = 34) {
  if (loaded <= 0) return false
  const firstVisibleRow = Math.floor(Math.max(0, scrollTop) / rowHeight) + 1
  return firstVisibleRow >= Math.max(1, loaded - Math.floor(chunkSize / 2))
}

export function yieldToBrowser() {
  return globalThis.scheduler?.yield
    ? globalThis.scheduler.yield()
    : new Promise(resolve => setTimeout(resolve, 0))
}

export function withColumnVisibility(definitions, fields, visibleFields) {
  const known = new Set(fields)
  const visible = new Set(visibleFields)
  let changed = false
  const next = definitions.map(column => {
    if (!known.has(column.field)) return column
    const hide = !visible.has(column.field)
    if (Boolean(column.hide) === hide) return column
    changed = true
    return { ...column, hide }
  })
  return changed ? next : definitions
}

// Keep work bounded and shrink batches if appending exceeds the frame budget.
export async function appendInBatches(rows, {
  append, isCurrent = () => true, yieldControl = yieldToBrowser,
  now = () => performance.now(), maxBatchSize = 50, budgetMs = 6,
}) {
  let size = maxBatchSize
  for (let offset = 0; offset < rows.length;) {
    await yieldControl()
    if (!isCurrent()) return false
    const batch = rows.slice(offset, offset + size)
    const start = now()
    append(batch, offset)
    const duration = now() - start
    offset += batch.length
    if (duration > budgetMs) size = Math.max(5, Math.floor(size * budgetMs / duration))
    else if (duration < budgetMs / 2) size = Math.min(maxBatchSize, size * 2)
  }
  return isCurrent()
}
