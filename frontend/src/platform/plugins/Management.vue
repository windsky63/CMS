<script setup>
import {language as uiLocale} from '../../i18n'
import { computed, onMounted, ref } from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import { requestJson, postJson } from '../../api/http'
const plugins=ref([]),enabled=ref([]),current=ref([]),plans=ref([]),events=ref([]),workers=ref([]),failures=ref([])
const loading=ref(false),busy=ref(false),error=ref(''),message=ref('')
const manifestNames=Object.fromEntries(Object.values(import.meta.glob('../../plugins/*/manifest.js',{eager:true,import:'default'})).map(p=>[p.id,p.name]))
const labels={
  approval:['审批流程','配置审批流程，发起业务审批，处理待办并跟踪审批进度。','mdi-file-sign'],
  listing:['表单与列表','配置表单展示和列表布局，让业务数据以合适的方式呈现。','mdi-table'],
  dashboard:['数据看板','通过图表和看板展示业务数据，支持布局编辑及版本恢复。','mdi-chart-box-outline'],
  assistant:['AI 助手','提供对话问答、知识检索和辅助建表能力，协助完成日常工作。','mdi-creation'],
  notifications:['消息通知','接收审批相关消息，集中查看个人通知及处理状态。','mdi-bell-outline'],
}
const nameOf=id=>plugins.value.find(p=>p.id===id)?.name||manifestNames[id]||labels[id]?.[0]||id
const added=computed(()=>enabled.value.filter(id=>!current.value.includes(id)))
const removed=computed(()=>current.value.filter(id=>!enabled.value.includes(id)))
const changed=computed(()=>added.value.length+removed.value.length)
const missing=computed(()=>plugins.value.filter(p=>enabled.value.includes(p.id)).flatMap(p=>(p.requires||[]).filter(id=>!enabled.value.includes(id)).map(id=>`${nameOf(p.id)}需要启用${nameOf(id)}`)))
const states=[['pending','等待投递','warning'],['done','已送达','success'],['dead','重试耗尽','error']]
const statusName=status=>({proposed:'待执行',applying:'执行中',applied:'已应用',pending:'等待投递',done:'已送达',dead:'重试耗尽'}[status]||status)
const time=value=>value?new Date(value).toLocaleString(uiLocale.value):'—'
async function load(){loading.value=true;error.value='';try{const d=await requestJson('/platform/plugins/manage/');plugins.value=d.plugins;current.value=[...d.enabled];enabled.value=[...d.enabled];plans.value=d.plans;events.value=d.events;workers.value=d.workers;failures.value=d.recent_failures;message.value=''}catch(e){error.value=e.message}finally{loading.value=false}}
async function propose(){busy.value=true;error.value='';message.value='';try{const d=await postJson('/platform/plugins/manage/',{enabled:enabled.value});message.value=`变更计划 #${d.plan_id} 已生成，等待部署人员在维护窗口应用并重启服务后生效。`;plans.value=(await requestJson('/platform/plugins/manage/')).plans}catch(e){error.value=e.message}finally{busy.value=false}}
onMounted(load)
</script>
<template>
  <div class="plugin-management">
    <PageHeader :title="$label(&quot;插件管理&quot;)"><template #actions><v-btn variant="tonal" prepend-icon="mdi-refresh" :disabled="busy||loading" @click="load"> {{ $label("刷新") }} </v-btn></template></PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
    <v-alert v-if="message" type="success" variant="tonal" class="mb-4">{{$label(message)}}</v-alert>
    <div class="catalog-heading"><div><h2> {{ $label("功能插件") }} </h2><p> {{ $label("按业务需要选择插件，组合你的工作空间。") }} </p></div><v-chip size="small" variant="tonal"> {{ $label("当前已启用") }} {{current.length}} / {{plugins.length}}</v-chip></div>
    <v-progress-linear v-if="loading" indeterminate color="primary" :aria-label="$label(&quot;正在加载插件&quot;)" class="mb-4"/>
    <div class="plugin-grid">
      <v-card v-for="p in plugins" :key="p.id" class="plugin-card" :class="{selected:enabled.includes(p.id)}" elevation="0">
        <div class="card-heading"><div class="plugin-icon"><v-icon :icon="labels[p.id]?.[2]||'mdi-puzzle-outline'" size="26"/></div><v-chip size="small" variant="tonal" :color="current.includes(p.id)?'success':undefined">{{current.includes(p.id)?$label("已启用"):$label("未启用")}}</v-chip></div>
        <h3>{{nameOf(p.id)}}</h3><div class="plugin-version">{{p.id}} · v{{p.version}}</div>
        <p class="plugin-description">{{p.description||labels[p.id]?.[1]||$label("此插件暂未提供功能描述。")}}</p>
        <div class="plugin-dependencies"><strong> {{ $label("依赖项") }} </strong><div v-if="p.requires.length" class="chips"><v-chip v-for="id in p.requires" :key="id" variant="outlined" size="small" :color="enabled.includes(id)?undefined:'warning'">{{nameOf(id)}}</v-chip></div><span v-else class="muted"> {{ $label("无依赖，可独立使用") }} </span></div>
        <div class="card-footer"><span>{{enabled.includes(p.id)===current.includes(p.id)?(current.includes(p.id)?$label("已激活"):$label("未激活")):enabled.includes(p.id)?$label("计划激活"):$label("计划停用")}}</span><v-switch v-model="enabled" :value="p.id" :aria-label="$label(&quot;启用{p0}&quot;,{p0:(nameOf(p.id))})" :disabled="loading||busy" hide-details inset density="comfortable" color="success" class="plugin-activation" :class="{ 'is-active': enabled.includes(p.id) }"/></div>
      </v-card>
    </div>
    <p v-if="!loading&&!plugins.length&&!error" class="empty"> {{ $label("暂无可用插件") }} </p>
    <div class="plan-bar"><div><strong>{{changed?$label("已选择 {p0} 项变更",{p0:(changed)}):$label("插件配置与当前运行状态一致")}}</strong><p v-if="changed"><span v-if="added.length"> {{ $label("启用：") }} {{added.map(nameOf).join('、')}}。</span><span v-if="removed.length"> {{ $label("停用：") }} {{removed.map(nameOf).join('、')}}。</span></p><p> {{ $label("生成计划后需由部署人员应用并重启服务；停用插件会保留历史数据。") }} </p></div><div class="plan-actions"><v-btn variant="text" :disabled="!changed||busy||loading" @click="enabled=[...current];message=''"> {{ $label("撤销选择") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="loading||!changed||!!missing.length" @click="propose"> {{ $label("预检并生成计划") }} </v-btn></div></div>
    <v-alert v-if="missing.length" type="warning" variant="tonal" class="mt-3">{{missing.join('；')}} {{ $label("。请先补齐依赖，或关闭依赖这些功能的插件。") }} </v-alert>
    <v-expansion-panels class="maintenance" variant="accordion"><v-expansion-panel>
      <v-expansion-panel-title><div><strong> {{ $label("运行与维护") }} </strong><p class="muted caption"> {{ $label("查看启停计划、消息投递及后台服务状态") }} </p></div></v-expansion-panel-title>
      <v-expansion-panel-text>
        <section><h3> {{ $label("最近变更计划") }} </h3><p> {{ $label("记录插件启停方案。“待执行”表示仅生成了计划，尚未改变运行状态。") }} </p><v-table><thead><tr><th> {{ $label("编号") }} </th><th> {{ $label("操作人") }} </th><th> {{ $label("状态") }} </th><th> {{ $label("目标启用插件") }} </th><th> {{ $label("创建时间") }} </th></tr></thead><tbody><tr v-for="plan in plans" :key="plan.id"><td>#{{plan.id}}</td><td>{{plan.actor__username||'—'}}</td><td>{{statusName(plan.status)}}</td><td>{{plan.enabled.map(nameOf).join('、')||$label("无")}}</td><td>{{time(plan.created_at)}}</td></tr><tr v-if="!plans.length"><td colspan="5" class="empty"> {{ $label("暂无变更计划") }} </td></tr></tbody></v-table></section>
        <section><h3> {{ $label("事件投递状态") }} </h3><p> {{ $label("插件之间的消息送达情况，例如审批变化后向消息通知插件发送通知。重试耗尽的消息需要维护人员排查。") }} </p><div class="chips"><v-chip v-for="state in states" :key="state[0]" :color="state[2]" variant="tonal">{{state[1]}}：{{events.find(e=>e.status===state[0])?.count||0}}</v-chip></div></section>
        <section><h3> {{ $label("事件工作进程") }} </h3><p> {{ $label("在后台持续投递消息，并重试失败任务。心跳表示进程最近有响应；点击页面顶部“刷新”获取最新状态。") }} </p><p v-if="!workers.length" class="empty"> {{ $label("尚未收到工作进程心跳，请维护人员确认后台事件服务已启动。") }} </p><v-list v-else bg-color="transparent"><v-list-item v-for="worker in workers" :key="worker.worker_id" :title="worker.worker_id" :subtitle="$label(&quot;最近心跳：{p0}&quot;,{p0:(time(worker.last_seen))})"><template #append><v-chip size="small" :color="Date.now()-new Date(worker.last_seen).getTime()<90000?'success':'warning'">{{Date.now()-new Date(worker.last_seen).getTime()<90000?$label("最近有响应"):$label("心跳过期")}}</v-chip></template></v-list-item></v-list></section>
        <section><h3> {{ $label("最近失败记录") }} </h3><p> {{ $label("保留历史失败信息，消息后续重试成功后，这里的历史记录仍会保留。") }} </p><p v-if="!failures.length" class="empty"> {{ $label("暂无失败记录") }} </p><v-list v-else bg-color="transparent"><v-list-item v-for="(failure,index) in failures" :key="index" :title="$label(&quot;投递 #{p0} · {p1} · {p2}&quot;,{p0:(failure.delivery_id),p1:(statusName(failure.status)),p2:(time(failure.created_at))})"><p class="failure-detail">{{failure.error}}</p></v-list-item></v-list></section>
      </v-expansion-panel-text>
    </v-expansion-panel></v-expansion-panels>
  </div>
</template>
<style scoped>
.plugin-management{max-width:1440px;margin:0 auto}
.catalog-heading,.card-heading,.card-footer,.plan-bar,.plan-actions{display:flex;align-items:center;justify-content:space-between;gap:16px}
.catalog-heading{margin-bottom:20px;flex-wrap:wrap}h2{font-size:18px}h3{font-size:17px}
.catalog-heading p,.plan-bar p,section>p{color:rgba(var(--v-theme-on-surface),.65);font-size:13px;line-height:1.8;margin-top:6px}
.plugin-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px}
.plugin-card{padding:22px 22px 0;border:1px solid rgba(var(--v-theme-on-surface),.12);border-radius:16px;display:flex;flex-direction:column;transition:border-color .18s,box-shadow .18s}
.plugin-card.selected{border-color:rgba(var(--v-theme-success),.65)}
.plugin-card:hover{box-shadow:0 5px 20px rgba(var(--v-theme-on-surface),.06)!important}
.plugin-icon{width:48px;height:48px;border-radius:13px;background:rgba(var(--v-theme-primary),.08);color:rgb(var(--v-theme-primary));display:grid;place-items:center}
.plugin-card h3{margin-top:20px}.plugin-version{margin-top:4px;color:rgba(var(--v-theme-on-surface),.55);font-size:12px}
.plugin-description{font-size:14px;line-height:1.8;margin:16px 0 20px;flex:1;color:rgba(var(--v-theme-on-surface),.72)}
.plugin-dependencies{min-height:70px;font-size:12px;padding-bottom:16px}.plugin-dependencies strong{display:block;margin-bottom:8px}
.chips{display:flex;gap:8px;flex-wrap:wrap}.muted{color:rgba(var(--v-theme-on-surface),.55)}
.card-footer{border-top:1px solid rgba(var(--v-theme-on-surface),.08);min-height:58px;font-size:13px}.card-footer :deep(.v-input){flex:0 0 auto}
.plugin-activation :deep(.v-switch__track){opacity:1;background:rgba(var(--v-theme-on-surface),.25)}
.plugin-activation.is-active :deep(.v-switch__track){background:rgb(var(--v-theme-success));opacity:1}
.plugin-activation.is-active :deep(.v-switch__thumb){background:var(--panel);color:rgb(var(--v-theme-success))}
.plugin-activation :deep(.v-selection-control--disabled){opacity:.6}
.plan-bar{margin-top:22px;padding:20px 24px;background:rgb(var(--v-theme-surface));border:1px solid rgba(var(--v-theme-on-surface),.12);border-radius:14px;flex-wrap:wrap}.plan-bar strong{font-size:14px}.plan-actions{flex-wrap:wrap}
.maintenance{margin-top:30px}.caption{font-size:12px;margin-top:6px;line-height:1.6}section{padding:20px 0}section+section{border-top:1px solid rgba(var(--v-theme-on-surface),.08)}section h3{font-size:15px}section>.chips,section .v-table{margin-top:14px}
.empty{padding:20px 0;color:rgba(var(--v-theme-on-surface),.55);font-size:13px}.failure-detail{white-space:pre-wrap;overflow-wrap:anywhere;color:rgb(var(--v-theme-error));font-size:13px}
@media(max-width:600px){.plugin-grid{grid-template-columns:1fr}.plan-bar{padding:18px}.plan-actions{width:100%}.plan-actions .v-btn{flex:1}}
</style>
