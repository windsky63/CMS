<script setup>
import {translateUi as uiCopy} from "../../i18n"
import {translateUi} from '../../i18n'
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { isNavigationFailure, NavigationFailureType, useRouter } from 'vue-router'
import { driver } from 'driver.js'
import 'driver.js/dist/driver.css'
import { enabledPlugins } from '../../platform/plugins/registry'
import { installRequestTransport, discardPreviewChanges } from '../../platform/requestTransport'
import {savePreviewReturnPath,clearPreviewReturnPath} from '../../platform/previewNavigation'
import { requestJson } from '../../api/http'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
import { workbenchTheme, managementTheme, setTheme } from '../../services/themeSettings'
import { tooltipsEnabled, setTooltipsEnabled } from '../../services/interfaceSettings'
import { visibleLessons, lessonRoute } from './lessons'
import { createTutorialRuntime } from './runtime'
import { createSample } from './samples'
import { installInteractionGuard, relatedElements } from './interaction'

const { account, apps, reload } = inject('erpApps')
const router = useRouter()
const opened=ref(false),search=ref(''),group=ref(''),error=ref(''),starting=ref(false)
const active=ref(null),index=ref(0),waiting=ref(false),available=ref(false),inSession=ref(false)
const ending=ref(false)
const catalog=computed(()=>visibleLessons(enabledPlugins.value).filter(item=>(!group.value||item.group===group.value)&&(translateUi(item.title)+' '+item.title).toLowerCase().includes((search.value||'').toLowerCase())))
const current=computed(()=>active.value?.steps[index.value])
let tour, observer, frame, timeout, advanceTimer, removeTransport, removeGuard, snapshot, projectId, target, observed=false, succeeded=false, advancing=false, generation=0
const events=['click','change','input','drop']
function visible(selector) {
 if(!selector)return null
 const matches=[...document.querySelectorAll(selector)]
 for(const node of matches){for(let parent=node.parentElement;parent;parent=parent.parentElement)if(parent.tagName==='DETAILS')parent.open=true}
 const candidates=matches.filter(node=>node.getClientRects().length&&getComputedStyle(node).visibility!=='hidden'&&!node.closest('[aria-hidden="true"]'))
 return candidates.find(node=>node.closest('.v-overlay--active'))||candidates[0]||null
}
function destroyTour(){tour?.destroy();tour=null;target=null;clearTimeout(timeout);clearTimeout(advanceTimer);advanceTimer=null}
function inputValue(){
 const node=visible(current.value?.target)
 const input=node?.matches('input,textarea')?node:node?.querySelector('input:not([type="file"]),textarea')
 return input?.value?.trim()||''
}
function completeInput(){
 if(current.value?.event!=='input'||!inputValue()||advancing||ending.value||starting.value)return
 observed=true;queueInspect()
}
function controls(){return [...document.querySelectorAll('.cms-tutorial-popover')]}
function syncFeedback(){
 const status=document.querySelector('.cms-tutorial-popover .tutorial-step-status')
 if(status){status.textContent=translateUi(error.value||(waiting.value?'正在定位组件…':''));status.hidden=!status.textContent;status.classList.toggle('is-error',!!error.value)}
 const retry=document.querySelector('.cms-tutorial-popover .tutorial-retry')
 if(retry)retry.hidden=!error.value
}
watch([error,waiting],syncFeedback)
function allowedElements(){
 const node=visible(current.value?.target)
 const components=current.value?.interactionTargets?.flatMap(selector=>[...document.querySelectorAll(selector)])||[node].filter(Boolean)
 return [...controls(),...components.flatMap(relatedElements)]
}
function queueInspect(){if(!frame)frame=requestAnimationFrame(()=>{frame=null;inspect()})}
function inspect(){
 const step=current.value
 if(!step||advancing||ending.value||starting.value)return
 const next=visible(step.target)
 available.value=!!next
 if(next&&next!==target){
  target=next;waiting.value=false;clearTimeout(timeout)
  tour?.highlight({element:next,popover:{title:translateUi(step.title),description:translateUi(step.text),showButtons:['close'],side:'bottom',align:'start',instruction:translateUi(step.event==='input'?'填写后按 Enter，或点击“填写完成”继续':'完成此操作后自动继续')}})
  // Driver's parent clipping lock would otherwise disable nested scroll panes.
  next.parentElement?.classList.remove('driver-active-element-parent-no-scroll')
  const focusable=next.matches('button,input,select,textarea,[tabindex]')?next:next.querySelector('input:not([type="file"]),button,textarea,[tabindex]')
  focusable?.focus({preventScroll:true})
 }
 if(observed&&(!step.request||succeeded)&&(!step.expect||visible(step.expect))&&(!step.gone||!visible(step.gone))&&(!step.idle||!next?.matches('.v-btn--loading,.v-btn--disabled'))){
  if(!advanceTimer)advanceTimer=setTimeout(()=>{advanceTimer=null;advance()},240)
 }
}
function interaction(event){
 const step=current.value,node=visible(step?.target)
 if(!step||advancing||ending.value||starting.value||!node||node.matches(':disabled,[aria-disabled="true"],.v-btn--disabled,.v-input--disabled'))return
 const inside=node.contains(event.target)
 const select=node.matches('.v-select,.v-autocomplete')||node.querySelector('.v-select,.v-autocomplete')
 if(select){
  if(event.type!=='click'||!event.target.closest('.v-overlay--active [role="option"],.v-overlay--active .v-list-item'))return
  if(!node.querySelector('[aria-expanded="true"]')&&!node.matches('[aria-expanded="true"]'))return
 }else if(step.event==='input'){
  const button=document.querySelector('.cms-tutorial-popover .tutorial-input-confirm')
  if(button)button.disabled=!inputValue()
  return
 }else if(step.event==='change'){
  if(!inside||!['change','drop'].includes(event.type))return
  if(event.target.type==='file'&&!event.target.files?.length)return
  if(event.type==='drop'&&!event.dataTransfer?.files?.length)return
 }else if(!inside||event.type!=='click')return
 observed=true;queueInspect()
}
function requestSucceeded(event){
 const rule=current.value?.request
 if(!observed||!rule)return
 if((Array.isArray(rule.method)?rule.method:[rule.method||'POST']).includes(event.detail.method)&&new RegExp(rule.path).test(new URL(event.detail.path,location.origin).pathname)){succeeded=true;queueInspect()}
}
async function navigate(path){
 const expected=router.resolve(path).fullPath
 const result=await router.replace(path)
 if(isNavigationFailure(result)&&!isNavigationFailure(result,NavigationFailureType.duplicated))throw new Error(uiCopy('页面切换未完成，请先关闭未保存内容'))
 await nextTick()
 if(router.currentRoute.value.fullPath!==expected)throw new Error(uiCopy('目标页面不可访问，请重新打开教程'))
}
async function showStep(){
 const token=++generation;destroyTour();error.value='';observed=false;succeeded=false;waiting.value=true;available.value=false
 const step=current.value
 if(step.route)await navigate(lessonRoute(active.value,projectId,step.route))
 await nextTick();if(token!==generation||!active.value)return
 tour=driver({animate:true,overlayOpacity:.35,stagePadding:7,stageRadius:12,popoverOffset:14,
  allowKeyboardControl:false,allowPageInteraction:true,allowScroll:true,allowedElements,overlayClickBehavior:'none',focus:'none',
  showButtons:['close'],closeBtnLabel:translateUi('退出教程'),popoverClass:'cms-tutorial-popover',
  onCloseClick:()=>finish(),onPopoverRender:(popover)=>{
   popover.closeButton.setAttribute('aria-label',translateUi('退出教程'));popover.closeButton.removeAttribute('title');popover.closeButton.innerHTML='<span class="mdi mdi-logout" aria-hidden="true"></span>'
   const progress=document.createElement('div');progress.className='tutorial-progress';progress.textContent=`${translateUi(active.value?.title)} · ${index.value+1} / ${active.value?.steps.length}`
   popover.title.before(progress)
   const status=document.createElement('p');status.className='tutorial-step-status';status.setAttribute('role','status');popover.description.after(status)
   const retry=document.createElement('button');retry.type='button';retry.className='tutorial-sample tutorial-retry';retry.textContent=translateUi('重新定位');retry.onclick=()=>{error.value='';showStep()};status.after(retry);syncFeedback()
   if(current.value?.event==='input'){
    const button=document.createElement('button');button.type='button';button.className='tutorial-sample tutorial-input-confirm';button.textContent=translateUi('填写完成');button.disabled=!inputValue();button.onclick=completeInput
    popover.description.after(button)
   }
   if(active.value?.sample&&current.value?.event==='change'&&target?.querySelector('input[type="file"]')){
    const button=document.createElement('button');button.type='button';button.className='tutorial-sample';button.textContent=translateUi('使用示例文件')
    button.onclick=async()=>{
     try{const input=target?.querySelector('input[type="file"]');if(input){button.disabled=true;const data=new DataTransfer();data.items.add(await createSample(active.value.sample));input.files=data.files;input.dispatchEvent(new Event('change',{bubbles:true}))}}
     catch(cause){error.value=cause.message}finally{button.disabled=false}
    };popover.description.after(button)
   }
  }})
 tour.highlight({popover:{title:translateUi(step.title),description:translateUi('正在准备操作组件…'),showButtons:['close']}})
 timeout=setTimeout(()=>{if(token===generation&&!available.value){waiting.value=false;error.value='操作组件未出现，请重新定位或退出教程。'}},12000)
 queueInspect()
}
async function start(lesson){
 if(starting.value||active.value||ending.value)return
 starting.value=true;observed=false;succeeded=false;error.value=''
 try{
  const example=await requestJson('/platform/tutorials/example/')
  const previous={path:router.currentRoute.value.fullPath,apps:apps.value,account:account.value,project:selectedProjectId.value,
   theme:workbenchTheme.value,management:managementTheme.value,tooltips:tooltipsEnabled.value,
   preferences:Object.fromEntries(Object.keys(localStorage).filter(key=>key.startsWith('pipecloud.')).map(key=>[key,localStorage.getItem(key)]))}
  const runtime=createTutorialRuntime(example,lesson.id)
  savePreviewReturnPath(previous.path)
  // This empty route runs the real page's leave guards and unmounts it before
  // installing the temporary transport. It never becomes the resting page.
  await navigate('/tutorials')
  snapshot=previous;removeTransport=installRequestTransport(runtime.request)
  apps.value=[runtime.app];account.value={...account.value,admin:true,administrator:true,permissions:runtime.app.permissions}
  projectId=runtime.app.id;setSelectedProjectId(projectId)
  active.value=lesson;index.value=0;opened.value=false;inSession.value=true
  await navigate(lessonRoute(lesson,projectId));await showStep()
 }catch(cause){if(snapshot)await finish();else clearPreviewReturnPath();opened.value=true;error.value=cause.message}
 finally{starting.value=false;queueInspect()}
}
async function advance(){
 if(!active.value||advancing)return
 advancing=true
 try{if(index.value===active.value.steps.length-1){await finish();return}index.value++;await showStep()}
 catch(cause){error.value=cause.message}
 finally{advancing=false;queueInspect()}
}
async function finish(){
 if(!snapshot||ending.value)return
 ending.value=true
 const previous=snapshot
 try{await discardPreviewChanges(()=>navigate('/tutorials'))}
 catch{error.value='退出教程失败，请重试';ending.value=false;return}
 active.value=null;error.value='';generation++;destroyTour()
 removeTransport?.();removeTransport=null;snapshot=null;inSession.value=false
 apps.value=previous.apps;account.value=previous.account
 restorePreferences(previous);clearPreviewReturnPath()
 opened.value=false
 try{await navigate(previous.path);await reload()}
 catch(cause){error.value=cause.message;await router.replace('/home')}
 finally{ending.value=false}
}
function restorePreferences(previous=snapshot){
 if(!previous)return
 setTheme(previous.theme);setTheme(previous.management,true);setTooltipsEnabled(previous.tooltips)
 for(const key of Object.keys(localStorage).filter(key=>key.startsWith('pipecloud.')))if(!(key in previous.preferences))localStorage.removeItem(key)
 for(const [key,value] of Object.entries(previous.preferences))localStorage.setItem(key,value)
 setSelectedProjectId(previous.project)
}
function onPageHide(){restorePreferences()}
function open(event={}){if(inSession.value||starting.value||ending.value)return;error.value='';search.value='';group.value=event?.pluginId==='pipecloud'?'PipeCloud':'';opened.value=true}
function onOpen(event){open(event.detail)}
onMounted(()=>{
 removeGuard=installInteractionGuard({enabled:()=>inSession.value&&!ending.value,getTarget:()=>visible(current.value?.target),getStep:()=>current.value,getControls:controls,completeInput})
 if(sessionStorage.getItem('erp.tutorial.active')){sessionStorage.removeItem('erp.tutorial.active');router.replace('/home')}
 window.addEventListener('pagehide',onPageHide)
 window.addEventListener('erp:tutorial-open',onOpen);window.addEventListener('erp:request-success',requestSucceeded)
 events.forEach(name=>document.addEventListener(name,interaction,true))
 observer=new MutationObserver(queueInspect);observer.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['class','style','disabled','aria-expanded']})
})
onBeforeUnmount(()=>{removeGuard?.();restorePreferences();generation++;destroyTour();observer?.disconnect();cancelAnimationFrame(frame);removeTransport?.();window.removeEventListener('pagehide',onPageHide);window.removeEventListener('erp:tutorial-open',onOpen);window.removeEventListener('erp:request-success',requestSucceeded);events.forEach(name=>document.removeEventListener(name,interaction,true))})
</script>
<template>
 <v-btn variant="text" icon :aria-label="$label(&quot;操作教程&quot;)" :disabled="!account.username||starting||ending" v-tooltip:bottom="$label('操作教程')" @click="open()"><v-icon icon="mdi-school-outline"/></v-btn>
 <v-dialog v-model="opened" max-width="850" scrollable :aria-label="$label(&quot;操作教程目录&quot;)">
  <v-card class="tutorial-catalog" rounded="xl"><div class="tutorial-catalog-header"><v-icon icon="mdi-school-outline" size="32" color="primary"/><div><h1>{{ $label("动手学会使用 CMS") }}</h1><p>{{ $label("选择课程，跟随步骤完成操作") }}</p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭教程目录&quot;)" @click="opened=false"/></div>
   <v-card-text><v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
    <v-text-field v-model="search" :label="$label(&quot;搜索想学习的操作&quot;)" prepend-inner-icon="mdi-magnify" variant="outlined" density="compact" clearable hide-details class="mb-4"/>
    <v-tabs v-model="group" class="tutorial-category-tabs" :aria-label="$label(&quot;教程分类&quot;)" color="primary" grow hide-slider selected-class="tutorial-category-active">
     <v-tab value="" rounded="lg" :ripple="false" prepend-icon="mdi-view-grid-outline">{{ $label("全部") }}</v-tab><v-tab value="基础平台" rounded="lg" :ripple="false" prepend-icon="mdi-application-outline">{{ $label("基础平台") }}</v-tab><v-tab value="PipeCloud" rounded="lg" :ripple="false" prepend-icon="mdi-pipe">PipeCloud</v-tab>
    </v-tabs>
    <div class="tutorial-course-grid"><button v-for="lesson in catalog" :key="lesson.id" class="tutorial-course" :disabled="starting" :aria-label="$label('开始 {title}',{title:$label(lesson.title)})" @click="start(lesson)"><span class="tutorial-course-group">{{$label(lesson.group)}}</span><strong>{{$label(lesson.title)}}</strong><span>{{lesson.steps.length}} {{ $label("个操作") }} <v-icon icon="mdi-arrow-right" size="18"/></span></button></div>
   </v-card-text></v-card>
 </v-dialog>
</template>
<style>
.driver-active .v-menu.driver-allowed-element{z-index:10001!important}
.cms-tutorial-popover.driver-popover{background:var(--panel,#fff);color:var(--text,#243044);border:1px solid var(--line,var(--line));border-radius:18px;padding:22px;box-shadow:0 16px 60px #10213b30;max-width:360px;font-family:inherit}
.cms-tutorial-popover .driver-popover-title{font-size:18px;line-height:1.5;margin-bottom:8px;font-weight:650}
.cms-tutorial-popover .driver-popover-description{font-size:14px;line-height:1.8;color:var(--text)}
.cms-tutorial-popover .driver-popover-close-btn{font-size:22px;top:8px;right:8px;color:var(--muted)}
.cms-tutorial-popover .driver-popover-instruction{font-size:12px;color:var(--muted);margin-top:12px}
.tutorial-progress{font-size:11px;color:rgb(var(--v-theme-primary));margin-bottom:10px;padding-right:16px}
.tutorial-sample{font:inherit;font-size:12px;color:rgb(var(--v-theme-primary));padding:8px 0;cursor:pointer}
.tutorial-catalog{background:var(--panel);color:var(--text)}
.tutorial-catalog-header{display:flex;align-items:center;gap:16px;padding:28px 28px 12px}
.tutorial-catalog-header>div{flex:1}
.tutorial-catalog-header h1{font-size:22px;font-weight:650}
.tutorial-catalog-header p{font-size:12px;color:var(--muted);margin-top:6px}
.tutorial-course-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.tutorial-course{display:flex;flex-direction:column;gap:12px;text-align:left;border:1px solid var(--line);padding:18px;border-radius:14px;background:var(--panel);transition:border-color .15s,background .15s}
.tutorial-course:hover,.tutorial-course:focus-visible{border-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.04)}
.tutorial-course-group{font-size:11px;color:rgb(var(--v-theme-primary))}
.tutorial-course strong{font-size:15px;font-weight:600}
.tutorial-course>span:last-child{display:flex;justify-content:space-between;font-size:12px;color:var(--muted)}@media(max-width:600px){.tutorial-course-grid{grid-template-columns:1fr}
.tutorial-catalog-header{padding:20px 20px 12px}
.tutorial-catalog-header h1{font-size:18px}}

.cms-tutorial-popover .driver-popover-close-btn{display:grid;place-items:center;width:32px;height:32px;top:12px;right:12px;border-radius:9px;font-size:18px;background:transparent;transition:color .15s}
.cms-tutorial-popover .driver-popover-close-btn:hover,.cms-tutorial-popover .driver-popover-close-btn:focus-visible{background:transparent;color:rgb(var(--v-theme-error));outline:2px solid rgba(var(--v-theme-primary),.3);outline-offset:2px}
.tutorial-progress{padding-right:28px;line-height:1.6}.tutorial-step-status{font-size:12px;color:var(--muted);margin-top:10px}.tutorial-step-status.is-error{color:rgb(var(--v-theme-error))}.tutorial-sample:disabled{opacity:.45;cursor:default}
.tutorial-category-tabs{padding:4px;margin:16px 0 20px;border:1px solid var(--line);border-radius:12px;background:rgba(var(--v-theme-on-surface),.035);height:48px!important}
.tutorial-category-tabs .v-slide-group__content{gap:4px}.tutorial-category-tabs [role="tab"]{min-width:0;min-height:38px;height:38px;border-radius:8px!important;font-size:13px;font-weight:550;letter-spacing:0;text-transform:none;color:var(--muted);background:transparent!important;transition:background .15s,color .15s,box-shadow .15s}
.tutorial-category-tabs [role="tab"][aria-selected="true"]{background:rgba(var(--v-theme-primary),.1)!important;color:rgb(var(--v-theme-primary));box-shadow:0 1px 4px #0000000a}.tutorial-category-tabs [role="tab"] .v-icon{font-size:18px}
.tutorial-category-tabs [role="tab"] .v-btn__overlay,.tutorial-category-tabs [role="tab"] .v-btn__underlay{opacity:0!important}.tutorial-category-tabs [role="tab"][aria-selected="false"]:hover{background:rgba(var(--v-theme-primary),.04)!important}.tutorial-category-tabs [role="tab"]:focus-visible{outline:2px solid rgba(var(--v-theme-primary),.3);outline-offset:-2px}
@media(max-width:600px){.tutorial-category-tabs [role="tab"]{padding:0 9px;font-size:12px}.tutorial-category-tabs [role="tab"] .v-icon{font-size:16px}}
</style>
