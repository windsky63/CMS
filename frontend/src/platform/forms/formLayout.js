export const layoutControls = [
  {type:'detail', title:'内嵌子表', icon:'mdi-table-plus'},
  {type:'group', title:'分组标题', icon:'mdi-format-section'},
  {type:'columns', title:'一行多列', icon:'mdi-view-column-outline'},
  {type:'description', title:'描述说明', icon:'mdi-text-box-outline'},
  {type:'tabs', title:'标签页', icon:'mdi-tab'},
]
export function layoutKeys(node) {
  return node.type==='field'?[node.key]:node.type==='tabs'?node.pages.flatMap(page=>page.fields):node.fields||[]
}
export function cleanLayout(layout, fields) {
 const keys=new Set(fields.map(field=>field.key)),used=new Set()
 const take=items=>(items||[]).filter(key=>{if(!keys.has(key)||used.has(key))return false;used.add(key);return true})
 return (layout||[]).flatMap(node=>{
  if(node.type==='field')return take([node.key]).length?[{...node}]:[]
  if(node.type==='group'){
   const {fields:legacyFields,...heading}=node
   return [heading,...take(legacyFields).map(key=>({id:`field:${key}`,type:'field',key}))]
  }
  if(node.type==='tabs')return [{...node,pages:node.pages.map(page=>({...page,fields:take(page.fields)}))}]
  return [{...node,...(node.fields?{fields:take(node.fields)}:{})}]
 })
}
export function completeLayout(layout, fields) {
  const nodes=cleanLayout(layout,fields),used=new Set(nodes.flatMap(layoutKeys))
  return [...nodes,...fields.filter(field=>!used.has(field.key)).map(field=>({id:`field:${field.key}`,type:'field',key:field.key}))]
}
export function createLayoutControl(type) {
  const id=globalThis.crypto?.randomUUID?.()||`layout-${Date.now()}-${Math.random().toString(36).slice(2)}`
  if(type==='detail')return {id,type,field:'',table_id:null}
  if(type==='description')return {id,type,text:'请填写说明内容'}
  if(type==='tabs')return {id,type,pages:[{title:'标签一',fields:[]},{title:'标签二',fields:[]}]}
  if(type==='group')return {id,type,title:'分组标题'}
 return {id,type,title:'',fields:[],...(type==='columns'?{columns:2}:{})}
}

export function placeLayoutField(layout, fields, key, target, position) {
  if(!layout?.length||key===target)return layout
  let nodes=completeLayout(layout,fields)
  nodes=nodes.flatMap(node=>{
    if(node.type==='field')return node.key===key?[]:[node]
    if(node.type==='tabs')return [{...node,pages:node.pages.map(page=>({...page,fields:page.fields.filter(item=>item!==key)}))}]
    return [{...node,...(node.fields?{fields:node.fields.filter(item=>item!==key)}:{})}]
  })
  const insert=items=>{const index=items.indexOf(target);if(index<0)return items;const next=[...items];next.splice(index+(['after','below'].includes(position)?1:0),0,key);return next}
  return nodes.flatMap(node=>{
    if(node.type==='field'&&node.key===target){const item={id:`field:${key}`,type:'field',key};return ['after','below'].includes(position)?[node,item]:[item,node]}
    if(node.type==='tabs')return [{...node,pages:node.pages.map(page=>({...page,fields:insert(page.fields)}))}]
    return [{...node,...(node.fields?{fields:insert(node.fields)}:{})}]
  })
}

export function assignLayoutFields(layout, fields, id, keys, pageIndex=0) {
 const nodes=completeLayout(layout,fields),target=nodes.find(node=>node.id===id)
 if(!target||!['columns','tabs'].includes(target.type)||target.type==='tabs'&&!target.pages[pageIndex])return layout
 const allowed=new Set(fields.map(field=>field.key)),chosen=[...new Set(keys)].filter(key=>allowed.has(key)),selected=new Set(chosen)
 return nodes.flatMap(node=>{
  if(node.type==='field')return selected.has(node.key)?[]:[node]
  if(node.type==='tabs')return [{...node,pages:node.pages.map((page,index)=>({...page,fields:node.id===id&&index===pageIndex?chosen:page.fields.filter(key=>!selected.has(key))}))}]
  if(node.fields)return [{...node,fields:node.id===id?chosen:node.fields.filter(key=>!selected.has(key))}]
  return [node]
 })
}

export function placeLayoutControl(layout, fields, {id,type,target=null,position='after'}) {
 const nodes=completeLayout(layout,fields)
 if(id&&id===target)return nodes
 const moving=id?nodes.find(node=>node.id===id):createLayoutControl(type)
 if(!moving)return nodes
 const remaining=nodes.filter(node=>node.id!==moving.id)
 const index=target==null?remaining.length:remaining.findIndex(node=>node.id===target)
 if(index<0)return nodes
 remaining.splice(index+(target!=null&&position==='after'?1:0),0,moving)
 return remaining
}
