export function initialValue(field,actorId) {
  const initial=field.initial
  if(initial?.mode==='actor')return actorId??null
  if(initial?.mode==='today')return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
  if(initial?.mode==='now')return new Date().toISOString()
  return initial?.value??null
}

export function initialValues(fields,actorId) {
  return Object.fromEntries(fields.filter(field=>field.initial).map(field=>[field.key,initialValue(field,actorId)]))
}
