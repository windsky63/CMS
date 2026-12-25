import { onBeforeUnmount, ref } from 'vue'
import { rectangleSelection, selectionRect } from './dragSelection.js'

export function useDragSelection({root,disabled,getSelection,setSelection}) {
  const box=ref(null)
  let gesture=null,frame=null,suppressClick=false
  const point=(event,element,rect)=>({
    x:Math.max(0,Math.min(element.clientWidth,event.clientX-rect.left-element.clientLeft))+element.scrollLeft,
    y:Math.max(0,Math.min(element.clientHeight,event.clientY-rect.top-element.clientTop))+element.scrollTop,
  })
  function render(){
    const own=gesture,element=root.value
    if(!own?.active||!element)return
    const viewport=element.getBoundingClientRect(),edge=32
    const speed=(position,start,end)=>position<start+edge?-Math.ceil(Math.min(1,(start+edge-position)/edge)*16):position>end-edge?Math.ceil(Math.min(1,(position-end+edge)/edge)*16):0
    element.scrollTop+=speed(own.pointer.clientY,viewport.top,viewport.bottom)
    element.scrollLeft+=speed(own.pointer.clientX,viewport.left,viewport.right)
    const rectangle=selectionRect(own.start,point(own.pointer,element,viewport))
    box.value={left:`${rectangle.left}px`,top:`${rectangle.top}px`,width:`${rectangle.right-rectangle.left}px`,height:`${rectangle.bottom-rectangle.top}px`}
    const next=rectangleSelection(rectangle,own.entries,own.initial,own.mode)
    if(next.join('|')!==own.last){own.last=next.join('|');setSelection(next)}
    frame=requestAnimationFrame(render)
  }
  function move(event){
    if(!gesture||event.pointerId!==gesture.id)return
    gesture.pointer=event
    if(!gesture.active&&Math.hypot(event.clientX-gesture.clientX,event.clientY-gesture.clientY)>=5){
      gesture.active=true;suppressClick=true
      root.value?.setPointerCapture?.(event.pointerId)
      render()
    }
    if(gesture.active)event.preventDefault()
  }
  function stop({restore=false}={}){
    const own=gesture
    if(!own)return
    gesture=null
    cancelAnimationFrame(frame);frame=null;box.value=null
    window.removeEventListener('pointermove',move)
    window.removeEventListener('pointerup',finish)
    window.removeEventListener('pointercancel',cancel)
    window.removeEventListener('keydown',key)
    window.removeEventListener('blur',cancel)
    if(root.value?.hasPointerCapture?.(own.id))root.value.releasePointerCapture(own.id)
    if(restore&&own.active)setSelection(own.initial)
  }
  function finish(event){
    if(event.pointerId!==gesture?.id)return
    if(gesture.active){gesture.pointer=event;cancelAnimationFrame(frame);render()}
    stop()
  }
  function cancel(){stop({restore:true})}
  function key(event){if(event.key==='Escape'){event.preventDefault();cancel()}}
  function start(event){
    suppressClick=false
    const element=root.value
    if(disabled()||gesture||!element||event.button!==0||event.pointerType!=='mouse')return
    if(event.target.closest('button,a,input,label,select,textarea,[role="button"],[role="combobox"],thead,.manager-location-heading,.selection-cell,.entry-menu-cell,.platform-icon,[data-selection-ignore]'))return
    // List rows contain usable whitespace. Icon tiles remain click targets throughout.
    const entry=event.target.closest('[data-file-id],[data-folder-id]')
    if(entry&&!entry.matches('.explorer-table tbody tr'))return
    const viewport=element.getBoundingClientRect()
    if(event.clientX>=viewport.left+element.clientLeft+element.clientWidth||event.clientY>=viewport.top+element.clientTop+element.clientHeight)return
    const entries=[...element.querySelectorAll('[data-file-id],[data-folder-id]')].map(node=>{
      const rect=node.getBoundingClientRect()
      return {key:node.dataset.fileId?`file:${node.dataset.fileId}`:`folder:${node.dataset.folderId}`,
        left:rect.left-viewport.left-element.clientLeft+element.scrollLeft,top:rect.top-viewport.top-element.clientTop+element.scrollTop,
        right:rect.right-viewport.left-element.clientLeft+element.scrollLeft,bottom:rect.bottom-viewport.top-element.clientTop+element.scrollTop}
    })
    event.preventDefault()
    gesture={id:event.pointerId,clientX:event.clientX,clientY:event.clientY,start:point(event,element,viewport),pointer:event,
      initial:[...getSelection()],entries,mode:event.ctrlKey||event.metaKey?'toggle':event.shiftKey?'add':'replace',active:false,last:null}
    window.addEventListener('pointermove',move,{passive:false})
    window.addEventListener('pointerup',finish)
    window.addEventListener('pointercancel',cancel)
    window.addEventListener('keydown',key)
    window.addEventListener('blur',cancel)
  }
  function click(event){if(suppressClick){event.preventDefault();event.stopPropagation();suppressClick=false}}
  onBeforeUnmount(()=>stop())
  return {box,start,click,cancel}
}
