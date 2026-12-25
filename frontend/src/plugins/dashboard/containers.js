export function flattenWidgets(widgets) {
  return widgets.flatMap(item=>[item,...(item.kind==='layout'?flattenWidgets(item.children.filter(Boolean)):[])])
}

export function detachWidget(widgets,id) {
  return widgets.filter(item=>item.id!==id).map(item=>item.kind==='layout'?{...item,children:item.children.map(child=>child?.id===id?null:child)}:item)
}

export function removeWidget(widgets,id) {
  const layout=widgets.find(item=>item.id===id&&item.kind==='layout')
  if(!layout)return detachWidget(widgets,id)
  return widgets.flatMap(item=>item.id===id?item.children.filter(Boolean).map(child=>({...child,start_row:true})):item)
}

export function resizeLayout(widgets,id,columns) {
  if(!Number.isInteger(columns)||columns<1||columns>4)return widgets
  const layout=widgets.find(item=>item.id===id&&item.kind==='layout')
  if(!layout)return widgets
  const overflow=layout.children.slice(columns).filter(Boolean).map(item=>({...item,start_row:true}))
  return widgets.flatMap(item=>item.id===id?[{...item,columns,children:Array.from({length:columns},(_,index)=>item.children[index]||null)},...overflow]:item)
}

export function placeInSlot(widgets,moving,layoutId,index) {
  if(moving.kind==='layout')return null
  const next=JSON.parse(JSON.stringify(widgets))
  const target=next.find(item=>item.id===layoutId&&item.kind==='layout')
  if(!target||!Number.isInteger(index)||index<0||index>=target.columns)return null
  const occupied=target.children[index]
  if(occupied?.id===moving.id)return null
  let sourceList=next,sourceIndex=next.findIndex(item=>item.id===moving.id)
  if(sourceIndex<0){
    const parent=next.find(item=>item.kind==='layout'&&item.children.some(child=>child?.id===moving.id))
    if(parent){sourceList=parent.children;sourceIndex=sourceList.findIndex(item=>item?.id===moving.id)}
  }
  if(occupied&&sourceIndex<0)return null
  const source=sourceIndex>=0?sourceList[sourceIndex]:null
  target.children[index]={...JSON.parse(JSON.stringify(moving)),width:12}
  if(source){
    if(occupied){
      const replacement={...occupied,width:source.width||12}
      if(source.start_row===undefined)delete replacement.start_row
      else replacement.start_row=source.start_row
      sourceList[sourceIndex]=replacement
    }
    else if(sourceList===next)sourceList.splice(sourceIndex,1)
    else sourceList[sourceIndex]=null
  }
  return next
}
