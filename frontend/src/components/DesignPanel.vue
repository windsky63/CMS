<script setup>
defineProps({title:{type:String,required:true},description:String,icon:{type:String,default:'mdi-tune-variant'},loading:Boolean})
</script>
<template>
  <v-card class="design-panel" elevation="0" :loading="loading">
    <header class="design-panel-head"><div class="design-panel-heading"><span class="design-panel-icon"><v-icon :icon="icon" size="22"/></span><div><h2>{{title}}</h2><p v-if="description">{{description}}</p></div></div><div v-if="$slots.actions" class="design-panel-actions"><slot name="actions"/></div></header>
    <div v-if="$slots.toolbar" class="design-panel-toolbar"><slot name="toolbar"/></div>
    <v-card-text class="design-panel-body"><slot/></v-card-text>
    <v-card-actions v-if="$slots.footer" class="design-panel-footer"><slot name="footer"/></v-card-actions>
  </v-card>
</template>
<style scoped>
.design-panel{display:flex;flex-direction:column;min-height:0;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--text)}.design-panel-head{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:18px 24px;border-bottom:1px solid var(--line);flex-shrink:0}.design-panel-heading{display:flex;align-items:center;gap:12px;min-width:0}.design-panel-icon{width:40px;height:40px;flex-shrink:0;display:grid;place-items:center;border-radius:8px;background:var(--panel-soft);color:var(--primary)}h2{font-size:16px;font-weight:700;line-height:1.5;color:var(--strong);margin:0}.design-panel-head p{font-size:12px;color:var(--muted);line-height:1.7;margin:4px 0 0}.design-panel-actions{display:flex;align-items:center;gap:8px;flex-shrink:0}.design-panel-toolbar{padding:14px 24px;border-bottom:1px solid var(--line);flex-shrink:0}.design-panel-body{flex:1;min-height:0;padding:24px!important;overflow-y:auto;overscroll-behavior:contain}.design-panel-footer{display:flex;gap:10px;padding:14px 24px!important;border-top:1px solid var(--line);background:var(--panel-soft);flex-shrink:0}.design-panel-body :deep(.design-section){border:1px solid var(--line);border-radius:8px;padding:20px;margin-bottom:20px;background:var(--panel)}.design-panel-body :deep(.design-section h3){font-size:14px;font-weight:600;color:var(--strong);margin-bottom:8px}.design-panel-body :deep(.design-section p),.design-panel-body :deep(.designer-note){font-size:12px;line-height:1.8;color:var(--muted);margin-bottom:16px}@media(max-width:700px){.design-panel-head{padding:16px;gap:12px;flex-wrap:wrap}.design-panel-body{padding:16px!important}.design-panel-toolbar{padding:12px 16px}.design-panel-footer{padding:12px 16px!important}.design-panel-heading{gap:10px}.design-panel-body :deep(.design-section){padding:16px}}
</style>
