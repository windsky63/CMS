<script setup>
import {ref,watch} from 'vue'
import PageHeader from '../components/PageHeader.vue'
import {askAssistant} from '../api/assistant'
import {selectedProjectId} from '../services/projectState'

import {requestJson,postJson} from '../api/http'
const input=ref(''),answer=ref(''),error=ref(''),busy=ref(false),proposal=ref(null)
input.value=sessionStorage.getItem('erp.aiPrompt')||'';sessionStorage.removeItem('erp.aiPrompt')
async function send(){busy.value=true;error.value='';answer.value='';proposal.value=null;try{await askAssistant([{role:'user',content:input.value}],{projectId:selectedProjectId.value},undefined,(kind,data)=>{if(kind==='delta')answer.value+=data.content||'';if(kind==='reset')answer.value='';if(kind==='error')error.value=data.message||data.error||'请求失败';if(kind==='table_preview')proposal.value=data;if(kind==='done'){if(data.answer)answer.value=data.answer;if(data.tableProposal)proposal.value=data.tableProposal}})}catch(e){error.value=e.message}finally{busy.value=false}}
async function apply(){try{const {token}=await requestJson('/assistant/csrf/');await postJson(`/business-tables/apply-proposal/?project_id=${selectedProjectId.value}`,{token:proposal.value.token},{headers:{'X-CSRFToken':token}});proposal.value=null;answer.value+='\n业务表已创建。'}catch(e){error.value=e.message}}
</script><template><div><PageHeader title="AI 助手"/><v-card class="module-panel" elevation="0"><p class="mb-4">查询框架文档，辅助设计通用业务表。模型密钥在服务器配置。</p><v-textarea v-model="input" label="你的需求"/><v-btn @click="send" :loading="busy" :disabled="!input.trim()">发送</v-btn><v-alert v-if="error" type="error">{{error}}</v-alert><pre style="white-space:pre-wrap" class="my-4">{{answer}}</pre><v-alert v-if="proposal" type="info">已生成建表草稿：{{JSON.stringify(proposal)}}。<v-btn @click="apply">确认创建</v-btn></v-alert></v-card></div></template>

