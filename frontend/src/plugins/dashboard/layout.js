const widths = [3, 4, 6, 8, 9, 12]
export const widgetWidth = item => widths.includes(item.width) ? item.width : 12
export const widgetStyle = item => ({
  gridColumn: `${item.start_row ? '1 / ' : ''}span ${widgetWidth(item)}`,
  ...(item.fixed_height ? {height:`${item.height}px`,minHeight:'80px'} : {minHeight:`${item.height || 160}px`}),
})

function rowsOf(widgets) {
  const rows = []
  let used = 12
  for (const item of widgets) {
    if (item.start_row || used + widgetWidth(item) > 12) { rows.push([]); used = 0 }
    rows.at(-1).push({...item}); used += widgetWidth(item)
  }
  return rows
}

export function placeWidget(widgets, moving, targetId, position) {
  if (moving.id === targetId || !['before','after','above','below'].includes(position)) return null
  const rows = rowsOf(widgets)
  const source = rows.find(row => row.some(item => item.id === moving.id))
  const item = {...moving}
  if (source) {
    source.splice(source.findIndex(item => item.id === moving.id), 1)
    if (!source.length) rows.splice(rows.indexOf(source), 1)
    else source.forEach(item => { item.width = 12 / source.length })
  }
  const target = rows.find(row => row.some(item => item.id === targetId))
  if (!target) return null
  if (['before','after'].includes(position)) {
    if (target.length >= 4) return null
    target.splice(target.findIndex(item => item.id === targetId) + (position === 'after' ? 1 : 0), 0, item)
    target.forEach(item => { item.width = 12 / target.length })
  } else {
    item.width = 12
    rows.splice(rows.indexOf(target) + (position === 'below' ? 1 : 0), 0, [item])
  }
  return rows.flatMap(row => row.map((item,index) => ({...item,start_row:index === 0})))
}

export function mergePageWidgets(all, page, prefix) {
  if (!prefix) return page
  const first = all.findIndex(item => item.id.startsWith(prefix))
  const remaining = all.filter(item => !item.id.startsWith(prefix))
  remaining.splice(first < 0 ? remaining.length : first, 0, ...page)
  return remaining
}
