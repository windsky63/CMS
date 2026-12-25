export function moveApplication(apps, sourceId, targetId) {
  const source = apps.findIndex(app => app.id === sourceId)
  const target = apps.findIndex(app => app.id === targetId)
  const next = [...apps]
  if (source < 0 || target < 0 || source === target) return next
  next.splice(target, 0, next.splice(source, 1)[0])
  return next
}
