// Values accepted by CMS have at most 12 decimal places. Compare without rounding 64-bit keys.
function scaled(value){
  const parts=String(value).match(/^([+-]?)([0-9]*)(?:[.]([0-9]*))?(?:e([+-]?[0-9]+))?$/i)
  if(!parts||(!parts[2]&&!parts[3]))return null
  const [,sign,whole,fraction='',exponent='0']=parts
  const shift=12+Number(exponent)-fraction.length
  if(shift<0||shift>40||whole.length>100)return null
  return BigInt((sign==='-'?'-':'')+whole+fraction+'0'.repeat(shift))
}
export function matches(rule,values,fields){
  let value=values[rule.field],target=rule.value
  if(typeof value==='string')value=value.trim()||null
  if(rule.op==='empty')return value==null
  if(rule.op==='filled')return value!=null
  if(value==null)return rule.op==='ne'
  if(['number','integer','money'].includes(fields.find(f=>f.key===rule.field)?.type)){
    value=scaled(value);target=scaled(target)
    if(value==null||target==null)return false
  }
  return {eq:value===target,ne:value!==target,gt:value>target,gte:value>=target,lt:value<target,lte:value<=target}[rule.op]
}
export function visibleFields(fields,values){
  return fields.filter(f=>!f.visible_if||matches(f.visible_if,values,fields)).map(f=>
    f.required_if?{...f,required:matches(f.required_if,values,fields)}:f)
}
