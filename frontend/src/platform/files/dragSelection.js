export function selectionRect(start, end) {
  return {left:Math.min(start.x,end.x),top:Math.min(start.y,end.y),right:Math.max(start.x,end.x),bottom:Math.max(start.y,end.y)}
}

export function rectangleSelection(rect, entries, initial=[], mode='replace') {
  const hits=rect.right>rect.left&&rect.bottom>rect.top?entries.filter(entry=>entry.right>rect.left&&entry.left<rect.right&&entry.bottom>rect.top&&entry.top<rect.bottom).map(entry=>entry.key):[]
  if(mode==='replace')return hits
  const result=new Set(initial)
  for(const key of hits){if(mode==='toggle'&&result.has(key))result.delete(key);else result.add(key)}
  return [...result]
}
