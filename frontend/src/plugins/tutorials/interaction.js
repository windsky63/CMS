// Teleported menus belong to a field only when that field references their ID.
// An unrelated open dialog/menu must never become interactive during a lesson.
export function relatedElements(target) {
 const result=new Set()
 for(const field of target?[target,...target.querySelectorAll('[aria-controls],[aria-owns]')]:[]){
  if(field.getAttribute('aria-expanded')!=='true')continue
  for(const attribute of ['aria-controls','aria-owns'])for(const id of (field.getAttribute(attribute)||'').split(/\s+/)){
   const element=id&&document.getElementById(id)
   if(element&&element.getClientRects().length)result.add(element.closest('.v-menu')||element)
  }
 }
 return [...result]
}

export function installInteractionGuard({enabled,getTarget,getStep,getControls,completeInput}) {
 const suppressed=new Set()
 const stop=event=>{if(event.cancelable)event.preventDefault();event.stopImmediatePropagation()}
 const contains=(nodes,node)=>node instanceof Node&&nodes.some(element=>element===node||element.contains(node))
 function scrollbar(event){
  const element=event.target instanceof Element?event.target:null
  if(!element)return false
  if(element===document.documentElement||element===document.body)return event.clientX>=document.documentElement.clientWidth||event.clientY>=document.documentElement.clientHeight
  const box=element.getBoundingClientRect(),style=getComputedStyle(element)
  const right=parseFloat(style.borderRightWidth)||0,bottom=parseFloat(style.borderBottomWidth)||0
  const width=element.offsetWidth-element.clientWidth-element.clientLeft-right
  const height=element.offsetHeight-element.clientHeight-element.clientTop-bottom
  return (width>2&&element.scrollHeight>element.clientHeight&&event.clientX>=box.right-right-width)||
   (height>2&&element.scrollWidth>element.clientWidth&&event.clientY>=box.bottom-bottom-height)
 }
 function regions(){
  const target=getTarget(),step=getStep()
  const components=step?.interactionTargets?step.interactionTargets.flatMap(selector=>[...document.querySelectorAll(selector)]):target?[target]:[]
  return {target,step,components,menus:components.flatMap(relatedElements),controls:getControls()}
 }
 function guard(event){
  if(!enabled())return
  const {target,step,components,menus,controls}=regions(),node=event.target
  const inControls=contains(controls,node),inComponent=contains(components,node),inMenu=contains(menus,node)
  const key=event.code||event.key
  if(event.type==='keyup'&&suppressed.has(key)){suppressed.delete(key);stop(event);return}
  if((event.type==='keydown'||event.type==='keypress')&&suppressed.has(key)){stop(event);return}
  if(event.type==='submit'){
   // Prevent implicit/programmatic form submits until the actual save control
   // is the active step. Input confirmation can never submit its parent form.
   if(step?.event==='input'||!event.submitter||!target?.contains(event.submitter))stop(event)
   return
  }
  if(!inControls&&!inComponent&&!inMenu){
   // Preserve native panning and scrollbar drags while blocking application
   // handlers. The subsequent click still goes through the normal gate.
   if(event.type.startsWith('touch')||event.pointerType==='touch'||
      (['pointerdown','pointerup','mousedown','mouseup'].includes(event.type)&&scrollbar(event))){event.stopImmediatePropagation();return}
   stop(event)
   if(event.type==='focusin'){
    const focusable=components.map(element=>element.matches('input,textarea,button,[tabindex]')?element:element.querySelector('input:not([type="file"]):not(:disabled),textarea:not(:disabled),button:not(:disabled),[tabindex]')).find(Boolean)
    if(focusable)focusable.focus({preventScroll:true});else node.blur?.()
   }
   return
  }
  if(event.type!=='keydown'||inControls)return
  if(event.key==='Escape'&&!inMenu&&!menus.some(menu=>menu.matches('.v-menu')||menu.closest('.v-menu'))){stop(event);return}
  if(step?.event==='input'&&inComponent&&(event.key==='Enter'||event.key==='Tab')){
   // IME confirmation must finish composing without triggering the form or
   // completing the lesson with an intermediate value.
   if(event.isComposing||event.keyCode===229){if(event.key==='Enter'){suppressed.add(key);event.stopImmediatePropagation()}return}
   if(event.key==='Enter'||String(node.value||'').trim()){
    stop(event);suppressed.add(key)
    if(!event.repeat)completeInput()
   }
  }
 }
 const events=['pointerdown','pointerup','mousedown','mouseup','click','dblclick','auxclick','contextmenu','touchstart','touchend','dragstart','dragover','drop','keydown','keypress','keyup','focusin','submit']
 for(const event of events)window.addEventListener(event,guard,{capture:true,passive:false})
 return ()=>{for(const event of events)window.removeEventListener(event,guard,true);suppressed.clear()}
}
