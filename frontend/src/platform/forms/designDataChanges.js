const scalar = field => !['json', 'attachment', 'member'].includes(field.type)
export const canConvertField = scalar
export const canBackfillField = field => scalar(field) && !field.required && !field.unique && !field.reference && !field.lookup

export function designDataChanges(schema, original, history) {
  const existing = new Set(original.fields.map(field => field.key))
  const additions = schema.fields.filter(field => !existing.has(field.key))
  const defaults = {}, copies = {}
  for (const field of additions) {
    const setting = history[field.key]
    if (!setting || setting.mode === 'none') continue
    if (!canBackfillField(field)) throw new Error('历史数据只能回填到新增的非必填、非唯一普通字段')
    if (setting.mode === 'copy') {
      if (!original.fields.some(source => source.key === setting.source && scalar(source))) throw new Error('请选择转换来源字段')
      copies[field.key] = setting.source
    } else if (setting.mode === 'default') {
      if (setting.value === '' || setting.value == null) throw new Error('请填写历史记录的回填值')
      defaults[field.key] = setting.value
    }
  }
  if (!Object.keys(defaults).length && !Object.keys(copies).length) return null
  const definition = { name: schema.name, fields: schema.fields }
  if (schema.layout) definition.layout = schema.layout
  if (typeof schema.recycleBinEnabled === 'boolean') definition.recycleBinEnabled = schema.recycleBinEnabled
  if (schema.emptyTrashVersion) definition.emptyTrashVersion = schema.emptyTrashVersion
  return { revision: schema.revision, definition, defaults, copy_from: copies }
}
