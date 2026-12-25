<script setup>
import DateInput from '../../platform/forms/DateInput.vue'
import {language as uiLocale} from '../../i18n'
import {computed,onMounted,ref,watch} from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import {postJson,requestJson} from '../../api/http'

const base='/open-api'
const keys=ref([]),users=ref([]),scopes=ref([]),applications=ref([]),entries=ref([])
const busy=ref(false),error=ref(''),admin=ref(false),tab=ref('keys')
const createOpen=ref(false),secretOpen=ref(false),secret=ref(''),issued=ref(null),probe=ref('')
const confirmation=ref(null),editor=ref({}),projectId=ref(null),tableIds=ref([])
const availableTables=computed(()=>applications.value.find(item=>item.id===projectId.value)?.tables||[])
const endpoint=computed(()=>`${window.location.origin}/api/pipecloud/open-api/v1`)
const kinds=[{title:'永久密钥',value:'permanent'},{title:'临时密钥',value:'temporary'}]
const statuses={active:'启用',disabled:'停用',revoked:'已撤销'}
const events={created:'创建',active:'启用',disabled:'停用',revoked:'撤销',rotated:'轮换',external_applications:'查询应用',external_tables:'查询表单',external_table:'读取结构',external_query:'查询记录',external_schema:'获取文档'}
const prettyTime=value=>value?new Date(value).toLocaleString(uiLocale.value):'—'
async function run(fn){busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function load(){
  const me=await requestJson('/accounts/me/')
  admin.value=Boolean(me.admin)
  if(!admin.value)return
  const [list,options,audit]=await Promise.all([requestJson(`${base}/keys/`),requestJson(`${base}/options/`),requestJson(`${base}/audit/`)])
  keys.value=list.keys;users.value=options.users;scopes.value=options.scopes;entries.value=audit.entries
}
function openCreate(){
  editor.value={name:'',purpose:'',actor_id:null,kind:'temporary',expires_at:'',scopes:scopes.value.map(item=>item.value),rate_limit:60,grants:[]}
  applications.value=[];projectId.value=null;tableIds.value=[];error.value='';createOpen.value=true
}
let optionsVersion=0
watch(()=>editor.value.actor_id,async value=>{
  const version=++optionsVersion
  applications.value=[];editor.value.grants=[];projectId.value=null;tableIds.value=[]
  if(!value)return
  try{const options=await requestJson(`${base}/options/?actor_id=${value}`);if(version===optionsVersion)applications.value=options.applications}
  catch(e){if(version===optionsVersion)error.value=e.message}
})
watch(projectId,()=>{tableIds.value=[]})
watch(()=>editor.value.kind,()=>{editor.value.expires_at=''})
function addGrants(){
  const app=applications.value.find(item=>item.id===projectId.value)
  if(!app)return
  for(const id of tableIds.value){
    if(!editor.value.grants.some(grant=>grant.project_id===app.id&&grant.table_id===id)){
      editor.value.grants.push({project_id:app.id,table_id:id,project_name:app.name,table_name:app.tables.find(item=>item.id===id)?.name})
    }
  }
  tableIds.value=[]
}
function showSecret(result){issued.value=result.key;secret.value=result.secret;probe.value='';secretOpen.value=true}
async function create(){
  if(tableIds.value.length)addGrants()
  const body={...editor.value,rate_limit:Number(editor.value.rate_limit),grants:editor.value.grants.map(({project_id,table_id})=>({project_id,table_id}))}
  if(body.kind==='temporary'){
    const date=new Date(body.expires_at)
    if(!body.expires_at||!Number.isFinite(date.getTime())||date<=new Date())throw Error('请设置未来的到期时间')
    body.expires_at=date.toISOString()
  }else body.expires_at=null
  const result=await postJson(`${base}/keys/`,body)
  createOpen.value=false;showSecret(result);await load()
}
async function applyAction(){
  const {key,status,rotate}=confirmation.value
  const result=rotate?await postJson(`${base}/keys/${key.id}/rotate/`,{revision:key.revision}):await postJson(`${base}/keys/${key.id}/`,{revision:key.revision,status},{method:'PATCH'})
  confirmation.value=null
  if(rotate)showSecret(result)
  await load()
}
async function copySecret(){
  if(!navigator.clipboard)throw Error('当前环境不支持自动复制，请选中密钥手动复制')
  await navigator.clipboard.writeText(secret.value)
}
async function verify(){
  const key=issued.value,grant=key.grants[0]
  const prefix=`${endpoint.value}/applications/${grant.project_id}/tables/${grant.table_id}`
  const url=key.scopes.includes('records.read')?`${prefix}/query/`:key.scopes.includes('tables.read')?`${prefix}/`:`${endpoint.value}/applications/`
  const isQuery=key.scopes.includes('records.read')
  const response=await fetch(url,{method:isQuery?'POST':'GET',credentials:'omit',headers:{Authorization:`Bearer ${secret.value}`,...(isQuery?{'Content-Type':'application/json'}:{})},...(isQuery?{body:JSON.stringify({page:1,page_size:1})}:{})})
  const result=await response.json()
  if(!response.ok)throw Error(`${result.message||'调用失败'}（HTTP ${response.status}）`)
  probe.value=`验证通过：HTTP ${response.status}，已使用密钥独立认证。请求标识：${response.headers.get('X-Request-ID')}`
}
async function downloadSchema(){
  const schema=await requestJson(`${base}/schema/`)
  const url=URL.createObjectURL(new Blob([JSON.stringify(schema,null,2)],{type:'application/json'}))
  const anchor=document.createElement('a');anchor.href=url;anchor.download='cms-openapi.json';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
onMounted(()=>run(load))
</script>

<template>
  <div class="management-ui open-api-page">
    <PageHeader :title="$label(&quot;开放接口&quot;)">
      <template #actions>
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :disabled="busy" @click="run(load)">{{ $label("刷新") }}</v-btn>
        <v-btn v-if="admin" color="primary" prepend-icon="mdi-key-plus" :disabled="busy" @click="openCreate">{{ $label("创建密钥") }}</v-btn>
      </template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
    <v-alert v-if="!admin&&!busy" type="warning" variant="tonal">{{ $label("该功能需要系统管理员权限。") }}</v-alert>
    <template v-if="admin">
      <p class="management-description">{{ $label("外部系统凭密钥读取已授权表单。永久密钥不自动到期；临时密钥到期失效。调用始终受绑定账户的当前权限限制。") }}</p>
      <v-tabs v-model="tab" color="primary"><v-tab value="keys">{{ $label("密钥管理") }}</v-tab><v-tab value="docs">{{ $label("接口文档") }}</v-tab><v-tab value="audit">{{ $label("调用记录") }}</v-tab></v-tabs>
      <v-card v-if="tab==='keys'" class="module-panel" elevation="0" :loading="busy">
        <v-table class="management-table" density="comfortable">
          <thead><tr><th>{{ $label("名称 / 调用账户") }}</th><th>{{ $label("类型 / 到期时间") }}</th><th>{{ $label("授权范围") }}</th><th>{{ $label("状态") }}</th><th>{{ $label("最后调用") }}</th><th>{{ $label("操作") }}</th></tr></thead>
          <tbody>
            <tr v-for="key in keys" :key="key.id" :data-key-name="key.name">
              <td><strong>{{key.name}}</strong><div class="management-muted">{{key.actor_name}} · {{key.masked}}</div><small>{{key.purpose}}</small></td>
              <td>{{key.kind==='permanent'?$label('永久密钥'):$label('临时密钥')}}<div class="management-muted">{{key.kind==='permanent'?$label('不自动过期'):prettyTime(key.expires_at)}}</div></td>
              <td><div v-for="grant in key.grants" :key="`${grant.project_id}:${grant.table_id}`">{{grant.project_name}} / {{grant.table_name}}</div><small class="management-muted">{{key.rate_limit}} {{ $label("次/分钟 ·") }} {{key.scopes.map(scope=>$label(scopes.find(item=>item.value===scope)?.title||scope)).join('、')}}</small></td>
              <td><v-chip size="small" :color="key.status==='active'&&!key.expired?'success':'default'">{{key.status==='revoked'?$label('已撤销'):key.expired?$label('已过期'):$label(statuses[key.status])}}</v-chip></td>
              <td>{{prettyTime(key.last_used_at)}}</td>
              <td class="key-actions">
                <v-btn v-if="key.status!=='revoked'&&!key.expired" size="small" variant="text" :disabled="busy" @click="confirmation={key,status:key.status==='active'?'disabled':'active'}">{{key.status==='active'?$label('停用'):$label('启用')}}</v-btn>
                <v-btn v-if="key.status==='active'&&!key.expired" size="small" variant="text" :disabled="busy" @click="confirmation={key,rotate:true}">{{ $label("轮换") }}</v-btn>
                <v-btn v-if="key.status!=='revoked'" size="small" variant="text" color="error" :disabled="busy" @click="confirmation={key,status:'revoked'}">{{ $label("撤销") }}</v-btn>
              </td>
            </tr>
            <tr v-if="!keys.length"><td colspan="6" class="management-empty">{{ $label("暂无密钥。创建密钥后，将其提供给被授权的外部系统。") }}</td></tr>
          </tbody>
        </v-table>
      </v-card>
      <v-card v-if="tab==='docs'" class="module-panel" elevation="0">
        <div class="section-head"><h2>{{ $label("接入方式") }}</h2><v-btn variant="tonal" :disabled="busy" @click="run(downloadSchema)">{{ $label("下载 OpenAPI 文档") }}</v-btn></div>
        <p>{{ $label("基础地址：") }}<code>{{endpoint}}</code></p>
        <p>{{ $label("请求头：") }}<code>{{ $label("Authorization: Bearer <后台获得的密钥>") }}</code>{{ $label("。使用 HTTPS，密钥保存在调用方服务端。无需登录 Cookie，密钥不能放入 URL。") }}</p>
        <v-table density="compact"><thead><tr><th>{{ $label("方法") }}</th><th>{{ $label("路径（相对基础地址）") }}</th><th>{{ $label("权限") }}</th></tr></thead><tbody>
          <tr><td>GET</td><td>/applications/</td><td>{{ $label("查询授权应用") }}</td></tr>
          <tr><td>GET</td><td>/applications/{project_id}/tables/</td><td>{{ $label("查询授权表单结构") }}</td></tr>
          <tr><td>GET</td><td>/applications/{project_id}/tables/{table_id}/</td><td>{{ $label("查询授权表单结构") }}</td></tr>
          <tr><td>POST</td><td>/applications/{project_id}/tables/{table_id}/query/</td><td>{{ $label("查询授权记录（只读）") }}</td></tr>
          <tr><td>GET</td><td>/openapi.json</td><td>{{ $label("任意有效密钥") }}</td></tr>
        </tbody></v-table>
        <p class="mt-4">{{ $label("记录查询示例（ID 从授权应用及表单接口取得）：") }}</p>
        <pre class="api-example">curl -X POST '{{endpoint}}/applications/APPLICATION_ID/tables/TABLE_ID/query/' \
  -H 'Authorization: Bearer &lt;API_KEY&gt;' \
  -H 'Content-Type: application/json' \
  --data '{"page":1,"page_size":50}'</pre>
        <p>{{ $label("支持分页、筛选、排序、字段选择和连续浏览，每页最多 500 条；暂不开放写入、关联展开、聚合、文件和管理操作。授权表单中的全部字段与记录均可读取。") }}</p>
        <p>{{ $label("错误状态：401 密钥无效或失效；403 接口权限不足；404 资源不存在或不可访问；400 参数无效；429 超出限额（按 Retry-After 重试）。通过 X-Request-ID 与调用记录定位请求。") }}</p>
      </v-card>
      <v-card v-if="tab==='audit'" class="module-panel" elevation="0">
        <p class="management-description">{{ $label("最近 200 条管理操作、读取及拒绝记录。密钥原文和业务数据不进入调用记录。") }}</p>
        <v-table class="management-table" density="compact"><thead><tr><th>{{ $label("时间") }}</th><th>{{ $label("密钥 / 账户") }}</th><th>{{ $label("操作") }}</th><th>{{ $label("结果") }}</th><th>{{ $label("请求标识") }}</th></tr></thead><tbody>
          <tr v-for="entry in entries" :key="entry.id"><td>{{prettyTime(entry.created_at)}}</td><td>{{entry.key_name||$label('未认证')}}<div class="management-muted">{{entry.actor||'—'}}</div></td><td>{{$label(events[entry.event]||entry.event)}}<div class="management-muted">{{entry.method}} {{entry.path}}</div></td><td>{{entry.status_code}}<div>{{entry.reason}}</div></td><td><small>{{entry.request_id}}</small></td></tr>
          <tr v-if="!entries.length"><td colspan="5" class="management-empty">{{ $label("暂无调用记录") }}</td></tr>
        </tbody></v-table>
      </v-card>
    </template>
  </div>

  <v-dialog v-model="createOpen" max-width="800" scrollable :persistent="busy">
    <v-card class="management-ui management-dialog">
      <v-card-title>{{ $label("创建接口密钥") }}</v-card-title>
      <v-card-text>
        <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
        <v-text-field v-model="editor.name" :label="$label(&quot;密钥名称&quot;)" maxlength="120" :disabled="busy"/>
        <v-text-field v-model="editor.purpose" :label="$label(&quot;用途&quot;)" maxlength="500" :disabled="busy"/>
        <v-select v-model="editor.actor_id" :items="users" item-title="username" item-value="id" :label="$label(&quot;调用账户&quot;)" :hint="$label(&quot;仅支持启用的非系统管理员账户，调用始终受该账户权限限制&quot;)" persistent-hint :disabled="busy"/>
        <div class="key-form-grid mt-4">
          <v-select v-model="editor.kind" :items="$uiOptions(kinds)" :label="$label(&quot;密钥类型&quot;)" :disabled="busy"/>
          <DateInput v-if="editor.kind==='temporary'" v-model="editor.expires_at" mode="datetime" :label="$label(&quot;到期时间（本地时间）&quot;)" :disabled="busy"/>
          <v-text-field v-model="editor.rate_limit" type="number" min="1" max="60000" :label="$label(&quot;每分钟调用上限&quot;)" :disabled="busy"/>
        </div>
        <v-select v-model="editor.scopes" :items="$uiOptions(scopes)" multiple chips :label="$label(&quot;允许调用的接口&quot;)" :disabled="busy"/>
        <h3 class="mb-3">{{ $label("授权表单") }}</h3>
        <p>{{ $label("选择调用账户有权读取的应用和表单，可添加多个应用。授权范围不会随新建表单自动扩大。") }}</p>
        <v-select v-model="projectId" :items="applications" item-title="name" item-value="id" :label="$label(&quot;选择应用&quot;)" :disabled="busy||!editor.actor_id"/>
        <v-select v-model="tableIds" :items="availableTables" item-title="name" item-value="id" :label="$label(&quot;选择表单&quot;)" multiple chips :disabled="busy||!projectId"/>
        <v-btn variant="tonal" :disabled="busy||!tableIds.length" @click="addGrants">{{ $label("添加授权表单") }}</v-btn>
        <div class="mt-3"><v-chip v-for="(grant,index) in editor.grants" :key="`${grant.project_id}:${grant.table_id}`" class="ma-1" closable :disabled="busy" @click:close="editor.grants.splice(index,1)">{{grant.project_name}} / {{grant.table_name}}</v-chip></div>
        <v-alert v-if="editor.actor_id&&!applications.length" type="info" variant="tonal" class="mt-3">{{ $label("该账户暂无可读取的表单，请先在角色与权限中配置访问范围。") }}</v-alert>
      </v-card-text>
      <v-card-actions><v-spacer/><v-btn :disabled="busy" @click="createOpen=false">{{ $label("取消") }}</v-btn><v-btn color="primary" :loading="busy" :disabled="!editor.name?.trim()||!editor.actor_id||!editor.scopes?.length||!editor.grants?.length&&!tableIds.length" @click="run(create)">{{ $label("生成密钥") }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
  <v-dialog v-model="secretOpen" max-width="720" persistent @after-leave="secret='';issued=null;probe=''">
    <v-card class="management-ui management-dialog">
      <v-card-title>{{ $label("密钥已生成，请保存") }}</v-card-title>
      <v-card-text>
        <v-alert type="warning" variant="tonal" class="mb-4">{{ $label("完整密钥仅显示这一次。关闭后无法找回，可通过轮换生成新密钥。") }}</v-alert>
        <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
        <v-textarea :model-value="secret" :label="$label(&quot;完整密钥&quot;)" readonly rows="3" autocomplete="off" spellcheck="false"/>
        <v-alert v-if="probe" type="success" variant="tonal">{{probe}}</v-alert>
      </v-card-text>
      <v-card-actions><v-btn :disabled="busy" @click="run(copySecret)">{{ $label("复制密钥") }}</v-btn><v-btn :loading="busy" @click="run(verify)">{{ $label("验证调用") }}</v-btn><v-spacer/><v-btn color="primary" :disabled="busy" @click="secretOpen=false">{{ $label("已保存，关闭") }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
  <v-dialog :model-value="!!confirmation" max-width="500" :persistent="busy" @update:model-value="value=>{if(!value)confirmation=null}">
    <v-card v-if="confirmation" class="management-ui management-dialog">
      <v-card-title>{{confirmation.rotate?$label('轮换密钥'):$label("{p0}密钥",{p0:($label(statuses[confirmation.status]))})}}</v-card-title>
      <v-card-text>
        <p>{{confirmation.key.name}}</p>
        <p>{{confirmation.rotate?$label('生成新密钥并立即撤销旧密钥，调用方需要更换凭据。'):confirmation.status==='revoked'?$label('撤销后不可恢复，后续调用将被拒绝。'):confirmation.status==='disabled'?$label('停用后拒绝后续调用，可再次启用。'):$label('恢复该密钥在现有授权范围内的调用。')}}</p>
        <v-alert v-if="error" type="error" variant="tonal">{{$label(error)}}</v-alert>
      </v-card-text>
      <v-card-actions><v-spacer/><v-btn :disabled="busy" @click="confirmation=null">{{ $label("取消") }}</v-btn><v-btn color="primary" :loading="busy" @click="run(applyAction)">{{ $label("确认") }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style src="../../styles/management.css"></style>
<style scoped>
.open-api-page{min-width:0}.key-actions{white-space:nowrap}.key-form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}.api-example{padding:16px;background:rgba(var(--v-theme-on-surface),.05);border-radius:8px;overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere}.open-api-page p{margin-bottom:14px}.open-api-page td{max-width:360px;overflow-wrap:anywhere}
</style>
