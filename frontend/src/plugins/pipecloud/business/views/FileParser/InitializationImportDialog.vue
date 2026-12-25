<script setup>
import {onBeforeUnmount,ref} from 'vue'
import {t} from '../../services/pipecloudState'

const dialog=ref(false),details=ref({})
let resolve
function close(confirmed){const pending=resolve;resolve=null;dialog.value=false;pending?.(confirmed)}
function open(value){close(false);details.value=value;dialog.value=true;return new Promise(done=>{resolve=done})}
onBeforeUnmount(()=>close(false))
defineExpose({open})
</script>

<template>
 <v-dialog v-model="dialog" max-width="540" persistent scrollable :aria-label="t('parserImportConfirmTitle')">
  <v-card class="initial-import-confirm" rounded="xl" data-tour="initial-import-dialog">
   <div class="initial-import-heading">
    <span class="initial-import-icon"><v-icon icon="mdi-database-import-outline" size="26"/></span>
    <div><h2>{{t('parserImportConfirmTitle')}}</h2><p>{{$label('核对以下信息后导入')}}</p></div>
    <v-btn icon="mdi-close" variant="text" :aria-label="$label('关闭导入确认')" @click="close(false)"/>
   </div>
   <v-card-text class="initial-import-body">
    <dl class="initial-import-summary">
     <div><dt>{{t('fileName')}}</dt><dd>{{details.filename||'—'}}</dd></div>
     <div><dt>{{$label('目标应用')}}</dt><dd>{{details.projectName||'—'}}</dd></div>
     <div><dt>{{$label('工作表')}}</dt><dd>{{details.sheet||'—'}}</dd></div>
     <div><dt>{{t('totalRows')}}</dt><dd class="initial-import-count">{{details.rowCount??'—'}}</dd></div>
    </dl>
   </v-card-text>
   <v-card-actions class="initial-import-actions"><v-spacer/><v-btn variant="text" @click="close(false)">{{t('cancel')}}</v-btn><v-btn data-tour="confirm-operation" color="primary" variant="flat" prepend-icon="mdi-check" @click="close(true)">{{t('confirmImport')}}</v-btn></v-card-actions>
  </v-card>
 </v-dialog>
</template>

<style scoped>
.initial-import-confirm{border:1px solid var(--line);background:var(--panel);color:var(--text)}.initial-import-heading{display:flex;align-items:center;gap:14px;padding:24px 24px 16px}.initial-import-heading>div{flex:1;min-width:0}.initial-import-heading h2{font-size:19px;font-weight:650;line-height:1.5}.initial-import-heading p{font-size:13px;color:var(--muted);margin-top:4px}.initial-import-icon{display:grid;place-items:center;flex:none;width:48px;height:48px;border-radius:14px;background:rgba(var(--v-theme-primary),.1);color:rgb(var(--v-theme-primary))}.initial-import-body{padding:20px var(--cms-dialog-padding,24px)}.initial-import-summary{margin:0;border:1px solid var(--line);border-radius:12px;overflow:hidden}.initial-import-summary>div{display:grid;grid-template-columns:88px minmax(0,1fr);gap:16px;padding:14px 16px}.initial-import-summary>div+div{border-top:1px solid var(--line)}.initial-import-summary dt{color:var(--muted);font-size:13px}.initial-import-summary dd{margin:0;overflow-wrap:anywhere;font-size:14px}.initial-import-count{font-weight:650;font-variant-numeric:tabular-nums;color:rgb(var(--v-theme-primary))}.initial-import-actions{padding:16px 24px;border-top:1px solid var(--line);gap:8px}@media(max-width:600px){.initial-import-heading{padding:20px 16px 16px;gap:10px}.initial-import-body{padding:16px}.initial-import-actions{padding:12px 16px}.initial-import-summary>div{grid-template-columns:72px minmax(0,1fr);gap:12px}}
</style>
