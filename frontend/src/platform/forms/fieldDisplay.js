export function displayFieldValue(field, row, pretty = false) {
  const value = row?.values?.[field?.key]
  if (!field || value === null || value === undefined || value === '') return '—'
  if (field.type === 'member') {
    const name = row.memberNames?.[field.key]
    return Array.isArray(name) ? name.join('、') : name || '—'
  }
  if (field.type === 'attachment') return row.attachmentFiles?.[field.key]?.map(file=>file.name).join('、') || '—'
  if (field.type === 'dictionary') return field.options?.find(option => option.value === value)?.title || String(value)
  if (field.type === 'boolean') return value ? '是' : '否'
  if (typeof value === 'object') return JSON.stringify(value, null, pretty ? 2 : undefined)
  return String(value)
}

export function recordTitle(table,row,titleField) {
  const field=table?.fields.find(item=>item.key===titleField)
  const value=field?displayFieldValue(field,row):'—'
  return value==='—'?table?.name||'':value
}
