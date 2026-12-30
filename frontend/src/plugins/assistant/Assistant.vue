<script setup>
import { frameText } from './frameText.js'
import { uuid } from '../../platform/uuid.js'
import ActionDrawer from '../../components/ActionDrawer.vue'
import {language as uiLocale} from '../../i18n'
import {computed,ref,reactive,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {translateUi,language} from '../../i18n'
import PageHeader from '../../components/PageHeader.vue'
import MarkdownMessage from './MarkdownMessage.vue'
import {askAssistant,fetchAssistantStatus,fetchAssistantHistory,saveAssistantHistory,fetchAssistantDocument} from '../../api/assistant'
import {selectedProjectId} from '../../services/projectState'
import {useRoute} from 'vue-router'
defineProps({embedded:Boolean})
const route=useRoute()

import {postJson} from '../../api/http'
const input=ref(''),error=ref(''),busy=ref(false),proposal=ref(null),status=ref(null),messageList=ref(null),followBottom=ref(true),pending=ref('')
const persistenceReady=ref(false),historyOwner=ref('')
const conversations=ref([]),activeId=ref(''),historyReady=ref(false),historyError=ref(''),historySearch=ref(''),historyOpen=ref(false),documentSection=ref(null)
const conversation=computed(()=>conversations.value.find(item=>item.id===activeId.value))
const messages=computed({get:()=>conversation.value?.messages||[],set:value=>{if(conversation.value)conversation.value.messages=value}})
const visibleConversations=computed(()=>conversations.value.filter(item=>item.title.toLowerCase().includes(historySearch.value.toLowerCase())))
import questions from './quickQuestions.js'
const quickQuestions=ref(questions.slice(0,4))
const composerInput=ref(null),copiedMessage=ref(null),copyError=ref('')
let copiedTimer
const questionIcons={'账号与权限':'mdi-shield-account-outline','应用与表单':'mdi-table-plus','数据导入':'mdi-database-import-outline','设计文件':'mdi-file-cad','施工业务':'mdi-pipe','看板设计':'mdi-chart-box-outline','开放接口':'mdi-api','部署维护':'mdi-server-outline'}
const fieldTypeLabel=type=>({text:'文本',number:'数值',integer:'整数',money:'金额',date:'日期',datetime:'日期时间',boolean:'是/否',enum:'枚举',json:'JSON',attachment:'附件'}[type]||type)
function refreshQuestion(index){const candidates=questions.filter(item=>!quickQuestions.value.includes(item));if(candidates.length)quickQuestions.value=quickQuestions.value.map((item,i)=>i===index?candidates[Math.floor(Math.random()*candidates.length)]:item)}
async function chooseQuestion(question){input.value=translateUi(question.question);await nextTick();composerInput.value?.focus()}
function resizeComposer(){const element=composerInput.value;if(!element)return;element.style.height='auto';element.style.height=`${Math.min(168,Math.max(52,element.scrollHeight))}px`;element.style.overflowY=element.scrollHeight>168?'auto':'hidden'}
watch(input,()=>nextTick(resizeComposer))
async function copyMessage(message,index){try{await navigator.clipboard.writeText(message.content);copiedMessage.value=index;copyError.value='';clearTimeout(copiedTimer);copiedTimer=setTimeout(()=>{copiedMessage.value=null},2000)}catch{copyError.value='复制失败，请选中回答内容后复制。'}}
function jumpToLatest(){followBottom.value=true;scroll()}
function rotateQuestions(){const offset=Math.floor(Math.random()*questions.length);quickQuestions.value=[...questions.slice(offset),...questions.slice(0,offset)].slice(0,4)}
let historyRevision=0, saving=false, queued=false
const changed = new Set()
async function persist(id=activeId.value){
 if(!historyReady.value||!persistenceReady.value)return
 if(id)changed.add(id)
 queued=true
 if(saving)return
 saving=true
 try{
  while(queued){
   queued=false
   const ids=new Set(changed)
   changed.clear()
   const order=conversations.value.map(item=>item.id)
   const changes=conversations.value.filter(item=>ids.has(item.id)).map(({id,title,messages})=>({
    id,title,messages:messages.slice(-100).map(({role,content,references})=>({
     role,content:content.slice(0,role==='user'?4000:24000),references:references||[]
    }))
   }))
   try{
    const result=await saveAssistantHistory({order,changes,revision:historyRevision},historyOwner.value)
    historyRevision=result.revision
    historyError.value=''
   }catch(cause){
    for(const id of ids)changed.add(id)
    historyError.value=cause.message
    if(cause.status===409)persistenceReady.value=false
    break
   }
  }
 }finally{saving=false}
}
function newConversation(){if(applying.value)return;const empty=conversations.value.find(item=>!item.messages.length);if(!empty&&conversations.value.length>=20){historyError.value='最多保留 20 个会话，请先删除不需要的聊天。';return}reset();const item=empty||{id:uuid(),title:'',messages:[]};if(!empty)conversations.value=[item,...conversations.value];activeId.value=item.id;historyOpen.value=false;if(!empty)persist()}
function selectConversation(item){
 if(applying.value)return
 if(activeId.value!==item.id){reset();activeId.value=item.id;scroll()}
 historyOpen.value=false
}
function deleteConversation(item){if(busy.value||applying.value)return;conversations.value=conversations.value.filter(row=>row.id!==item.id);if(activeId.value===item.id){activeId.value=conversations.value[0]?.id||'';if(!activeId.value)return newConversation()}persist(null)}
async function showReference(reference){try{documentSection.value=await fetchAssistantDocument(reference)}catch(cause){error.value=cause.message}}
const plans=ref([]),applying=ref(false)
const completedAction=ref(null)
const toolLabel=name=>({dashboard_plan_page:'新建看板页面',dashboard_plan_metrics:'更新看板配置'}[name]||name)
const previewWidgets=plan=>plan.preview?.page_id?(plan.preview.widgets||[]).filter(widget=>widget.id.startsWith('p'+plan.preview.page_id.replaceAll('-','_')+'__')):plan.preview?.widgets||[]
let controller, activeStream, generation=0, disposed=false
function interruptReply(){
 if(!busy.value)return
 activeStream?.flush()
 const reply=messages.value.at(-1)
 if(reply?.role==='assistant'&&!reply.content)reply.content='已停止生成。'
 controller?.abort()
 busy.value=false
 persist()
}
function reset(){interruptReply();generation++;plans.value=[];proposal.value=null;completedAction.value=null;input.value='';error.value='';busy.value=false}
watch(selectedProjectId,()=>{reset();if(historyReady.value)newConversation()})
onBeforeUnmount(()=>{disposed=true;interruptReply();generation++;clearTimeout(copiedTimer)})
onMounted(async()=>{
 fetchAssistantStatus().then(data=>{status.value=data}).catch(()=>{status.value=null})
 try{const data=await fetchAssistantHistory();if(disposed)return;historyRevision=data.revision||0;persistenceReady.value=true;historyOwner.value=data.storageScope;conversations.value=data.conversations||[];activeId.value=conversations.value[0]?.id||'';historyReady.value=true;if(!activeId.value)newConversation()}catch(cause){historyError.value=cause.message;conversations.value=[{id:uuid(),title:'',messages:[]}];activeId.value=conversations.value[0].id;historyReady.value=true}
})
async function scroll(){await nextTick();if(followBottom.value&&messageList.value)messageList.value.scrollTop=messageList.value.scrollHeight}
watch(()=>messages.value.at(-1)?.content,scroll)
function trackScroll(){const list=messageList.value;followBottom.value=list.scrollHeight-list.scrollTop-list.clientHeight<80}
function notice(content){messages.value.push({role:'assistant',content:translateUi(content)});scroll();persist()}
async function cancelPlan(plan){if(applying.value)return;applying.value=true;const current=generation;try{await postJson(`/platform/ai/plans/${plan.id}/cancel/?project_id=${selectedProjectId.value}`,{});if(current===generation)plans.value=plans.value.filter(item=>item.id!==plan.id)}catch(cause){if(current===generation)error.value=cause.message}finally{applying.value=false}}
async function confirmPlan(plan){if(applying.value)return;const current=generation;applying.value=true;error.value='';try{const response=await postJson(`/platform/ai/plans/${plan.id}/confirm/?project_id=${selectedProjectId.value}`,{});if(current===generation){if(response.result?.entry_path?.startsWith('/apps/'))completedAction.value={title:'看板页面已创建',path:response.result.entry_path};plans.value=plans.value.filter(item=>item.id!==plan.id);notice('操作计划已执行。')}}catch(cause){if(current===generation)error.value=cause.message}finally{applying.value=false}}
input.value=sessionStorage.getItem('erp.aiPrompt')||'';sessionStorage.removeItem('erp.aiPrompt')
async function send(){
 if(busy.value||applying.value||!historyReady.value||!input.value.trim())return
 if(conversation.value&&!conversation.value.title)conversation.value.title=input.value.trim().slice(0,50)
 const current=generation;busy.value=true;error.value='';proposal.value=null;plans.value=[];followBottom.value=true;pending.value='正在生成回答'
 messages.value.push({role:'user',content:input.value.trim()});input.value=''
 const history=messages.value.filter(item=>item.content.trim()).slice(-9).map(({role,content})=>({role,content:content.slice(0,4000)}))
 const reply=reactive({role:'assistant',content:'',references:[]});messages.value.push(reply);scroll();controller=new AbortController()
 const stream=activeStream=frameText(text=>{if(current===generation)reply.content+=text})
 try{await askAssistant(history,{projectId:selectedProjectId.value,route:route.path,locale:language.value},controller.signal,(kind,data)=>{
  if(current!==generation)return
  if(kind==='source')reply.references.push(data)
  if(kind==='delta')stream.append(data.content||'')
  if(kind==='reset'){stream.clear();reply.content=''}
  if(kind==='status')pending.value=translateUi(data.message)||pending.value
  if(kind==='error')error.value=data.message||data.error||'请求失败'
  if(kind==='action_plan')plans.value.push(data)
  if(kind==='table_preview')proposal.value=data
  if(kind==='done'){stream.flush();if(data.answer)reply.content=data.answer;if(data.tableProposal)proposal.value=data.tableProposal}
 })}catch(cause){if(current===generation&&cause.name!=='AbortError')error.value=cause.message}
 finally{stream.flush();if(current===generation){activeStream=null;if(!reply.content)reply.content=controller.signal.aborted?'已停止生成。':plans.value.length||proposal.value?'操作计划已准备，请审阅后确认。':'暂未收到回答，请重试。';busy.value=false;pending.value='';scroll();persist()}}
}
async function apply(){if(applying.value)return;const current=generation;applying.value=true;try{const response=await postJson(`/business-tables/apply-proposal/?project_id=${selectedProjectId.value}`,{token:proposal.value.token});if(current===generation){if(response.table?.id)completedAction.value={title:'表单已创建',path:`/apps/${selectedProjectId.value}?form=${response.table.id}`};proposal.value=null;notice('业务表已创建。')}}catch(cause){if(current===generation)error.value=cause.message}finally{applying.value=false}}
function keydown(event){if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();send()}}
</script>
<template>
 <div class="assistant-chat" :class="{'is-embedded':embedded}">
  <PageHeader v-if="!embedded" :title="$label(&quot;AI 助手&quot;)"/>
  <div class="assistant-workspace">
   <button v-if="historyOpen" class="history-backdrop" :aria-label="$label(&quot;收起聊天列表&quot;)" @click="historyOpen=false"/>
   <aside class="conversation-sidebar" :class="{'is-open':historyOpen}" :aria-label="$label(&quot;会话记录&quot;)">
    <button class="new-conversation" :disabled="busy||applying||!historyReady" @click="newConversation"><v-icon icon="mdi-plus" size="20"/>{{ $label("新对话") }}</button>
    <v-text-field v-model="historySearch" :label="$label(&quot;搜索聊天&quot;)" prepend-inner-icon="mdi-magnify" density="compact" variant="solo" flat rounded="lg" hide-details class="history-search"/>
    <div class="history-label"><span>{{ $label("会话记录") }}</span><span>{{conversations.length}} / 20</span></div>
    <div class="conversation-list">
     <div v-for="item in visibleConversations" :key="item.id" class="conversation-row" :class="{active:item.id===activeId}">
      <button class="conversation-select" :disabled="applying" :aria-current="item.id===activeId?'true':undefined" @click="selectConversation(item)"><strong>{{item.title||$label('新对话')}}</strong><small>{{item.messages.length?$label('{count} 条消息',{count:item.messages.filter(message=>message.content).length}):$label('尚未提问')}}</small></button>
      <v-btn class="conversation-delete" icon="mdi-close" size="x-small" variant="text" :aria-label="$label(&quot;删除会话 {p0}&quot;,{p0:(item.title||$label('新对话'))})" v-tooltip:bottom="$label('删除会话')" :disabled="busy||applying" @click="deleteConversation(item)"/>
     </div>
     <p v-if="historyReady&&!visibleConversations.length" class="history-empty">{{ $label("没有找到相关会话") }}</p>
     <v-progress-linear v-if="!historyReady" indeterminate color="primary"/>
    </div>
    <div class="conversation-note"><v-icon icon="mdi-cloud-check-outline" size="15"/><span>{{persistenceReady?$label('聊天记录按当前账号保存'):$label('聊天记录暂未同步')}}</span></div>
    <v-alert v-if="historyError" type="warning" variant="tonal" density="compact" class="mt-2">{{$label(historyError)}}</v-alert>
   </aside>
   <section class="conversation-main">
    <div class="chat-toolbar">
     <v-btn class="history-toggle" icon="mdi-menu" size="small" variant="text" :aria-label="$label(&quot;聊天列表&quot;)" :aria-expanded="historyOpen" @click="historyOpen=!historyOpen"/>
     <span class="chat-session-title">{{conversation?.title||$label('新对话')}}</span><v-spacer/>
     <span class="assistant-mode"><i :class="{online:status?.configured}"/>{{status?.configured?$label('智能问答'):$label('本地指南')}}</span>
     <v-btn icon="mdi-square-edit-outline" size="small" variant="text" :aria-label="$label(&quot;新对话&quot;)" v-tooltip:bottom="$label('新对话')" :disabled="busy||applying||!historyReady" @click="newConversation"/>
    </div>
    <div class="message-scroll-area">
     <div ref="messageList" class="chat-messages" aria-live="polite" aria-relevant="additions text" @scroll="trackScroll">
      <div class="chat-content">
       <div v-if="!messages.length" class="chat-welcome">
        <div class="welcome-symbol"><v-icon icon="mdi-chat-processing-outline" size="30"/></div>
        <span class="welcome-eyebrow">{{ $label("CMS · AI 助手") }}</span><h3>{{ $label("有什么可以帮你？") }}</h3>
        <p>{{ $label("从一个问题开始，查阅功能文档，") }}<br class="desktop-break"/>{{ $label("或一起完成表单与看板设计。") }}</p>
        <div class="welcome-capabilities"><span><v-icon icon="mdi-table-plus"/>{{ $label("辅助建表") }}</span><span><v-icon icon="mdi-chart-box-outline"/>{{ $label("搭建看板") }}</span><span><v-icon icon="mdi-book-open-page-variant-outline"/>{{ $label("查阅文档") }}</span></div>
       </div>
       <article v-for="(message,index) in messages" :key="index" class="chat-message" :class="message.role">
        <div class="message-avatar" aria-hidden="true"><v-icon v-if="message.role==='assistant'" icon="mdi-creation" size="18"/><v-icon v-else icon="mdi-account-outline" size="18"/></div>
        <div class="message-body"><small class="message-author">{{message.role==='user'?$label('你'):$label('系统助手')}}</small>
         <div class="chat-bubble"><MarkdownMessage v-if="message.content" :content="message.content"/><span v-else class="thinking-dots" :aria-label="$label(&quot;正在思考&quot;)"><i/><i/><i/></span></div>
         <p v-if="busy&&index===messages.length-1&&message.role==='assistant'" class="retrieval-status" role="status"><i/>{{ $label(pending)||$label('正在思考')}}</p>
         <details v-if="message.references?.length" class="message-references"><summary>{{$label('参考资料（{count}）',{count:message.references.length})}}</summary><div class="reference-list"><button v-for="reference in message.references" :key="`${reference.documentId}-${reference.sectionId}`" class="reference-link" @click="showReference(reference)"><v-icon icon="mdi-file-document-outline" size="16"/><span><strong>{{reference.title||reference.documentId}}</strong><small>{{reference.section||$label('阅读文档章节')}}</small></span><v-icon icon="mdi-arrow-top-right" size="14"/></button></div></details>
         <div v-if="message.role==='assistant'&&message.content&&!(busy&&index===messages.length-1)" class="message-actions"><v-btn :icon="copiedMessage===index?'mdi-check':'mdi-content-copy'" size="x-small" variant="text" :aria-label="copiedMessage===index?$label('已复制'):$label('复制回答')" v-tooltip:bottom="copiedMessage===index?$label('已复制'):$label('复制回答')" @click="copyMessage(message,index)"/></div>
        </div>
       </article>
       <v-alert v-if="error||copyError" type="warning" variant="tonal" density="compact" class="my-3">{{$label(error||copyError)}}</v-alert>
   <v-alert v-if="proposal" type="info" variant="tonal" class="my-3"><h3>{{ $label("建表草稿 ·") }} {{proposal.config?.name||proposal.name}}</h3><v-table density="compact"><thead><tr><th>{{ $label("字段") }}</th><th>{{ $label("类型") }}</th><th>{{ $label("约束") }}</th></tr></thead><tbody><tr v-for="field in proposal.config?.fields||proposal.fields||[]" :key="field.key"><td>{{field.label}}</td><td>{{$label(fieldTypeLabel(field.type))}}</td><td>{{[field.required?$label('必填'):'',field.unique?$label('唯一'):'',field.reference?$label('关联'):''].filter(Boolean).join(' · ')}}</td></tr></tbody></v-table><p class="text-caption my-2">{{ $label("确认后在当前应用创建，不导入或修改既有业务数据。") }}</p><v-btn :loading="applying" @click="apply">{{ $label("确认创建") }}</v-btn></v-alert>
   <v-card v-for="plan in plans" :key="plan.id" variant="outlined" class="pa-4 mt-4"><h3>{{ $label("待确认操作 ·") }} {{$label(toolLabel(plan.tool))}}</h3><p>{{ $label("有效期至") }} {{new Date(plan.expires_at).toLocaleString(uiLocale)}}</p><p v-if="plan.preview?.name">{{ $label("新建页面：") }}{{plan.preview.name}}</p><v-list v-if="plan.preview?.widgets" density="compact"><v-list-item v-for="widget in previewWidgets(plan)" :key="widget.id" :title="widget.title" :subtitle="widget.kind==='text'?$label('文本与说明'):widget.kind==='extension'?$label('施工业务组件'):$label('指标')+' · '+(widget.chart||'table')"/></v-list><div class="my-3"><ActionDrawer :heading="$label('查看完整方案')" icon="mdi-code-json">
        <pre class="plan-preview">{{JSON.stringify(plan.preview,null,2)}}</pre>
      </ActionDrawer></div><v-btn color="primary" :loading="applying" :disabled="busy" @click="confirmPlan(plan)">{{ $label("确认执行") }}</v-btn><v-btn :disabled="applying" @click="cancelPlan(plan)">{{ $label("取消") }}</v-btn></v-card>
   <v-alert v-if="completedAction" type="success" variant="tonal" class="my-3">{{$label(completedAction.title)}}<v-btn :to="completedAction.path" variant="text">{{ $label("打开查看") }}</v-btn></v-alert>

      </div>
     </div>
     <v-btn v-if="messages.length&&!followBottom" class="jump-latest" prepend-icon="mdi-arrow-down" size="small" variant="flat" @click="jumpToLatest">{{ $label("回到最新") }}</v-btn>
    </div>
    <div class="chat-composer">
     <div v-if="!messages.length" class="quick-start-area">
      <div class="quick-heading"><span>{{ $label("可以这样问") }}</span><button :disabled="busy||applying" @click="rotateQuestions"><v-icon icon="mdi-refresh" size="14"/>{{ $label("换一组") }}</button></div>
      <div class="quick-questions"><div v-for="(question,index) in quickQuestions" :key="question.question" class="quick-question-row">
       <button class="quick-question" :disabled="busy||applying" v-tooltip:top="$label(question.question)" @click="chooseQuestion(question)"><v-icon :icon="questionIcons[question.group]" size="14"/><span>{{$label(question.question)}}</span></button>
       <button class="quick-refresh" :disabled="busy||applying" :aria-label="$label('更换问题 {index}',{index:index+1})" v-tooltip:top="$label('换一个问题')" @click="refreshQuestion(index)"><v-icon icon="mdi-refresh" size="16"/></button>
      </div></div>
     </div>
     <div v-if="status&&!status.configured&&!messages.length" class="local-mode-note"><v-icon icon="mdi-information-outline" size="15"/>{{ $label("当前可检索系统指南，智能设计需先配置 AI 服务。") }}</div>
     <div class="composer-box" :class="{'is-busy':busy}">
      <textarea ref="composerInput" v-model="input" :aria-label="$label(&quot;你的需求&quot;)" :placeholder="$label(&quot;输入你的问题，或描述想完成的操作…&quot;)" rows="2" maxlength="4000" :disabled="busy||applying||!historyReady" @keydown="keydown"/>
      <button v-if="busy" class="composer-send stop-generation" :aria-label="$label(&quot;停止生成&quot;)" v-tooltip:top="$label('停止生成')" @click="controller?.abort()"><v-icon icon="mdi-stop" size="19"/></button>
      <button v-else class="composer-send" :aria-label="$label(&quot;发送&quot;)" v-tooltip:top="$label('发送')" :disabled="!input.trim()||applying||!historyReady" @click="send"><v-icon icon="mdi-send-outline" size="20"/></button>
     </div>
     <div class="composer-footer"><small>{{ $label("Enter 发送 · Shift + Enter 换行") }}</small><small><v-icon icon="mdi-book-open-outline" size="12"/>{{status?.knowledge?.documentCount||0}} {{ $label("份功能文档") }}</small></div>
    </div>
   </section>
  </div>
  <v-dialog :model-value="!!documentSection" max-width="850" scrollable @update:model-value="!$event&&(documentSection=null)"><v-card v-if="documentSection" class="document-reader"><v-card-title class="d-flex align-center ga-3"><v-icon icon="mdi-book-open-page-variant-outline" size="22"/><span>{{documentSection.title||documentSection.section}}</span><v-spacer/><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭文档&quot;)" @click="documentSection=null"/></v-card-title><v-card-text><div class="reference-content"><MarkdownMessage :content="documentSection.content||''"/></div></v-card-text><v-card-actions><v-spacer/><v-btn @click="documentSection=null">{{ $label("关闭") }}</v-btn></v-card-actions></v-card></v-dialog>
 </div>
</template>
<style scoped>
.assistant-chat{--assistant-accent:var(--v-theme-primary);--assistant-ink:var(--v-theme-on-surface);height:calc(100dvh - 130px);min-height:420px;display:flex;flex-direction:column;background:rgb(var(--v-theme-surface));border-radius:12px;overflow:hidden;color:rgb(var(--assistant-ink))}.assistant-chat.is-embedded{height:100%;min-height:0;border-radius:0}
.assistant-workspace{position:relative;display:flex;flex:1;min-height:0}.conversation-sidebar{width:248px;flex:0 0 248px;padding:18px 12px 12px;border-right:1px solid rgba(var(--assistant-ink),.09);background:rgba(var(--assistant-ink),.035);display:flex;flex-direction:column;min-height:0}
button{font:inherit}button:disabled{opacity:.45;cursor:not-allowed}button:focus-visible,summary:focus-visible{outline:2px solid rgb(var(--assistant-accent));outline-offset:3px}.new-conversation{display:flex;align-items:center;justify-content:center;gap:6px;min-height:42px;border:1px solid rgba(var(--assistant-accent),.35);border-radius:10px;background:rgb(var(--v-theme-surface));color:rgb(var(--assistant-accent));font-size:13px;font-weight:650}.new-conversation:not(:disabled):hover{background:rgba(var(--assistant-accent),.07)}
.history-search{flex:none;margin-top:14px}.history-search :deep(.v-field){background:rgba(var(--assistant-ink),.035);font-size:12px}.history-search :deep(.v-field__input){min-height:38px;padding-top:7px;padding-bottom:7px}.history-search :deep(.v-label){font-size:12px}.history-label{display:flex;justify-content:space-between;margin:22px 8px 9px;font-size:10px;font-weight:650;letter-spacing:.07em;color:rgba(var(--assistant-ink),.45)}.conversation-list{min-height:0;flex:1;overflow:auto;scrollbar-width:thin}.conversation-row{display:flex;align-items:center;margin-bottom:4px;border-radius:9px}.conversation-row:hover,.conversation-row.active{background:rgba(var(--assistant-accent),.09)}.conversation-select{flex:1;min-width:0;display:grid;gap:4px;padding:11px 6px 11px 10px;text-align:left}.conversation-select strong{font-size:12px;font-weight:550;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.conversation-select small{font-size:10px;color:rgba(var(--assistant-ink),.45)}.conversation-delete{opacity:0;color:rgba(var(--assistant-ink),.5);margin-right:4px}.conversation-row:hover .conversation-delete,.conversation-row.active .conversation-delete,.conversation-row:focus-within .conversation-delete{opacity:1}.conversation-note{display:flex;justify-content:center;align-items:center;gap:6px;padding-top:13px;margin-top:10px;border-top:1px solid rgba(var(--assistant-ink),.08);color:rgba(var(--assistant-ink),.45);font-size:10px}.history-empty{text-align:center;padding:22px 6px;font-size:12px;opacity:.5}
.conversation-main{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0}.chat-toolbar{display:flex;align-items:center;gap:12px;padding:9px 24px;min-height:48px;flex:none;border-bottom:1px solid rgba(var(--assistant-ink),.06)}.chat-session-title{min-width:0;max-width:55%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;color:rgba(var(--assistant-ink),.65)}.assistant-mode{display:flex;align-items:center;gap:6px;white-space:nowrap;font-size:10px;color:rgba(var(--assistant-ink),.45)}.assistant-mode i{width:6px;height:6px;border-radius:50%;background:rgba(var(--assistant-ink),.3)}.assistant-mode i.online{background:rgb(var(--assistant-accent))}.history-toggle,.history-backdrop{display:none}
.message-scroll-area{position:relative;min-height:0;flex:1;display:flex;flex-direction:column}.chat-messages{min-height:0;flex:1;overflow-y:auto;padding:30px clamp(20px,3vw,48px) 16px;scrollbar-width:thin;overscroll-behavior:contain}.chat-content{max-width:760px;margin:0 auto;min-height:100%;display:flow-root}.chat-welcome{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:230px;padding:20px 0 30px;text-align:center}.welcome-symbol{display:grid;place-items:center;width:58px;height:58px;border-radius:18px;background:rgba(var(--assistant-accent),.09);color:rgb(var(--assistant-accent));margin-bottom:18px}.welcome-eyebrow{font-size:10px;letter-spacing:.16em;color:rgba(var(--assistant-ink),.4)}.chat-welcome h3{font-size:25px;font-weight:600;letter-spacing:.02em;margin:8px 0 10px}.chat-welcome p{font-size:13px;line-height:1.9;color:rgba(var(--assistant-ink),.5)}.welcome-capabilities{display:flex;flex-wrap:wrap;justify-content:center;gap:18px;margin-top:22px}.welcome-capabilities span{display:flex;align-items:center;gap:5px;font-size:11px;color:rgba(var(--assistant-ink),.55)}.welcome-capabilities .v-icon{font-size:16px;color:rgb(var(--assistant-accent))}
.chat-message{display:flex;align-items:flex-start;gap:12px;margin-bottom:27px}.message-avatar{width:32px;height:32px;flex:0 0 32px;display:grid;place-items:center;border-radius:9px;background:rgba(var(--assistant-accent),.1);color:rgb(var(--assistant-accent))}.user .message-avatar{background:rgba(var(--assistant-ink),.06);color:rgba(var(--assistant-ink),.55)}.message-body{min-width:0;flex:1}.message-author{display:block;padding-top:1px;margin-bottom:5px;font-size:10px;font-weight:650;color:rgba(var(--assistant-ink),.5)}.chat-bubble{font-size:13px;line-height:1.85;overflow-wrap:anywhere}.user .chat-bubble{padding:3px 0;color:rgba(var(--assistant-ink),.8)}.chat-bubble :deep(.assistant-markdown p){margin:0 0 9px}.chat-bubble :deep(.assistant-markdown h2){font-size:18px}.message-actions{display:flex;margin-top:4px;color:rgba(var(--assistant-ink),.4)}.message-references{margin-top:12px;padding-top:9px;border-top:1px solid rgba(var(--assistant-ink),.08);font-size:11px}.message-references summary{width:fit-content;cursor:pointer;color:rgb(var(--assistant-accent));font-weight:600}.reference-list{display:grid;gap:6px;margin-top:8px}.reference-link{display:flex;align-items:center;gap:9px;padding:9px 10px;border-radius:7px;text-align:left;background:rgba(var(--assistant-accent),.04);width:100%}.reference-link>span{display:grid;flex:1;gap:2px;min-width:0}.reference-link strong{font-size:11px;font-weight:550}.reference-link small{font-size:10px;opacity:.6}.reference-link:hover{background:rgba(var(--assistant-accent),.09)}
.thinking-dots{display:flex;gap:5px;padding:8px 0}.thinking-dots i{width:6px;height:6px;background:rgb(var(--assistant-accent));border-radius:50%;animation:thinking 1.2s infinite}.thinking-dots i:nth-child(2){animation-delay:.15s}.thinking-dots i:nth-child(3){animation-delay:.3s}.retrieval-status{display:flex;align-items:center;gap:7px;margin-top:10px;font-size:11px;color:rgba(var(--assistant-ink),.55)}.retrieval-status i{width:6px;height:6px;border-radius:50%;background:rgb(var(--assistant-accent))}.jump-latest{position:absolute;bottom:10px;left:50%;transform:translateX(-50%);border:1px solid rgba(var(--assistant-ink),.1);box-shadow:0 4px 18px #0001}
.chat-composer{flex:none;padding:10px clamp(20px,3vw,48px) 16px}.chat-composer>div{max-width:760px;margin-inline:auto}.quick-heading{display:flex;align-items:center;justify-content:space-between;margin-bottom:9px;font-size:11px;color:rgba(var(--assistant-ink),.45)}.quick-heading button{display:flex;align-items:center;gap:4px;font-size:10px;color:rgb(var(--assistant-accent));padding:3px}.quick-questions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-bottom:10px}.quick-question-row{display:flex;min-width:0;overflow:hidden;border:1px solid rgba(var(--assistant-ink),.1);border-radius:9px;background:rgba(var(--assistant-accent),.025)}.quick-question-row:hover{border-color:rgba(var(--assistant-accent),.45);background:rgba(var(--assistant-accent),.06)}.quick-question{display:flex;align-items:center;gap:7px;min-width:0;flex:1;padding:8px 2px 8px 10px;text-align:left;font-size:11px;line-height:1.5}.quick-question>.v-icon{flex:none;color:rgb(var(--assistant-accent))}.quick-question small{display:flex;align-items:center;gap:5px;margin-bottom:4px;color:rgb(var(--assistant-accent));font-size:10px}.quick-question span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:rgba(var(--assistant-ink),.7)}.quick-refresh{display:grid;place-items:center;flex:0 0 30px;color:rgba(var(--assistant-ink),.4)}.quick-refresh:hover{color:rgb(var(--assistant-accent));background:rgba(var(--assistant-accent),.07)}.local-mode-note{display:flex;align-items:center;gap:6px;margin-bottom:9px!important;color:rgba(var(--assistant-ink),.5);font-size:10px;line-height:1.6}
.composer-box{display:flex;align-items:flex-end;gap:10px;padding:10px 9px 9px 15px;border:1px solid rgba(var(--assistant-ink),.16);border-radius:16px;background:rgb(var(--v-theme-surface));box-shadow:0 6px 24px rgba(var(--assistant-ink),.055);transition:border-color .15s,box-shadow .15s}.composer-box:focus-within{border-color:rgba(var(--assistant-accent),.7);box-shadow:0 0 0 3px rgba(var(--assistant-accent),.08)}.composer-box textarea{display:block;flex:1;min-width:0;width:100%;height:52px;min-height:52px;max-height:168px;resize:none;padding:5px 0;border:0;outline:0;background:transparent;color:inherit;font:inherit;font-size:13px;line-height:1.7;scrollbar-width:thin}.composer-box textarea::placeholder{color:rgba(var(--assistant-ink),.35)}.composer-send{display:grid;place-items:center;width:38px;height:38px;flex:0 0 38px;border-radius:11px;background:rgb(var(--assistant-accent));color:rgb(var(--v-theme-on-primary))}.composer-send:disabled{opacity:1;background:rgba(var(--assistant-ink),.09);color:rgba(var(--assistant-ink),.28)}.composer-send:not(:disabled):hover{background:rgba(var(--assistant-accent),.85)}.composer-footer{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:8px!important;color:rgba(var(--assistant-ink),.4)}.composer-footer small{display:flex;align-items:center;gap:4px;font-size:9px}.plan-preview{white-space:pre-wrap;overflow-wrap:anywhere;max-height:280px;overflow:auto;margin:12px 0}.reference-content{font-size:14px;line-height:1.85}.document-reader :deep(.v-card-title){white-space:normal;font-size:16px}
@keyframes thinking{0%,60%,100%{transform:translateY(0);opacity:.4}30%{transform:translateY(-3px);opacity:1}}
@media(prefers-reduced-motion:reduce){.thinking-dots i{animation:none}.composer-box{transition:none}}
@media(max-width:720px){.conversation-sidebar{display:none}.conversation-sidebar.is-open{display:flex;position:absolute;inset:0 auto 0 0;z-index:3;width:248px;background:rgb(var(--v-theme-surface));box-shadow:8px 0 28px #0002}.history-backdrop{display:block;position:absolute;inset:0 0 0 248px;z-index:2;background:rgba(0,0,0,.25)}.history-toggle{display:inline-flex}.chat-toolbar{padding:6px 12px;gap:8px}.chat-messages{padding:20px 17px 12px}.chat-composer{padding:8px 14px 12px}.chat-welcome{min-height:210px;padding-top:8px}.chat-welcome h3{font-size:22px}.quick-questions{gap:6px}.quick-question{padding:8px 3px 8px 9px;font-size:10px}.quick-refresh{flex-basis:25px}.welcome-capabilities{gap:12px}.conversation-delete{opacity:1}.composer-footer small{font-size:8px}}
@media(max-height:700px){.chat-welcome{min-height:170px;padding-block:8px}.welcome-symbol{width:42px;height:42px;border-radius:13px;margin-bottom:10px}.welcome-capabilities{margin-top:12px}.chat-welcome p{font-size:12px}.quick-question small{display:none}.quick-question{padding-block:8px}}
</style>
