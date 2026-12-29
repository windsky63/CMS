export function displayFieldValue(field, row, pretty = false) {
  const value = field?.lookup?.live&&row?.references?row.references[field.lookup.source]?.values?.[field.lookup.field]:row?.values?.[field?.key]
  if (!field || value === null || value === undefined || value === '') return '—'
  if(field.limits&&['number','money','integer'].includes(field.type)){
    const {digits,percent,suffix}=field.limits
    if(digits!=null||percent||suffix){
      const fmt=new Intl.NumberFormat('zh-CN',{style:percent?'percent':'decimal',minimumFractionDigits:digits??0,maximumFractionDigits:digits??12})
      return fmt.format(String(value))+(suffix||'')
    }
  }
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
  const parts=(titleField||'').split(',').map(key=>table?.fields.find(f=>f.key===key)).filter(Boolean)
  return parts.map(field=>row?.directoryNames?.[field.key]||displayFieldValue(field,row)).filter(v=>v!=='—').join(' / ')||table?.name||''
}
