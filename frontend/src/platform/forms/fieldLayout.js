export const fieldWidths = [
  { title: '整行', value: 12 }, { title: '半行', value: 6 },
  { title: '三分之一行', value: 4 }, { title: '四分之一行', value: 3 },
]
export const fieldSpan = field => fieldWidths.some(item => item.value === field.layout?.span) ? field.layout.span : 6
export const fieldStyle = field => ({ '--field-span': fieldSpan(field), ...(field.layout?.start_row ? { gridColumn: `1 / span ${fieldSpan(field)}` } : {}) })

export function fieldRows(fields) {
  const rows = []
  let used = 12
  for (const field of fields) {
    const span = fieldSpan(field)
    if (field.layout?.start_row || used + span > 12) { rows.push([]); used = 0 }
    rows.at(-1).push(field); used += span
  }
  return rows
}

export function swapRowFields(fields, firstKey, secondKey) {
  const row=fieldRows(fields).find(items=>items.length===2&&items[0].key===firstKey&&items[1].key===secondKey)
  if(!row)return fields
  const [first,second]=row,index=fields.findIndex(field=>field.key===firstKey),next=[...fields]
  const inSlot=(field,slot)=>{const copy={...field};if(slot.layout)copy.layout={...slot.layout};else delete copy.layout;return copy}
  next.splice(index,2,inSlot(second,first),inSlot(first,second))
  return next
}

// Work on copies: hovering never changes the saved draft or the original fields.
export function placeField(fields, dragged, targetKey, position) {
  if (dragged.key === targetKey || !['before', 'after', 'above', 'below'].includes(position)) return null
  const rows = fieldRows(fields).map(row => row.map(field => ({ ...field, layout: { ...field.layout } })))
  const sourceRow = rows.find(row => row.some(field => field.key === dragged.key))
  let moving = { ...dragged, layout: { ...dragged.layout } }
  if (sourceRow) {
    moving = sourceRow.splice(sourceRow.findIndex(field => field.key === dragged.key), 1)[0]
    if (!sourceRow.length) rows.splice(rows.indexOf(sourceRow), 1)
    else for (const field of sourceRow) field.layout.span = 12 / sourceRow.length
  }
  const targetRow = rows.find(row => row.some(field => field.key === targetKey))
  if (!targetRow) {
    if (rows.length) return null
    rows.push([moving]); moving.layout.span = 12
  } else if (position === 'before' || position === 'after') {
    if (targetRow.length >= 4) return null
    const index = targetRow.findIndex(field => field.key === targetKey) + (position === 'after' ? 1 : 0)
    targetRow.splice(index, 0, moving)
    for (const field of targetRow) field.layout.span = 12 / targetRow.length
  } else {
    moving.layout.span = 12
    rows.splice(rows.indexOf(targetRow) + (position === 'below' ? 1 : 0), 0, [moving])
  }
  for (const row of rows) row.forEach((field, index) => {
    if (index === 0) field.layout.start_row = true
    else delete field.layout.start_row
  })
  return rows.flat()
}
