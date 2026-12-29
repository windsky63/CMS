<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { applicationFeatures, designExtensions } from './plugins/registry'
import { translateUi } from '../i18n'
const props=defineProps({projectId:Number,active:Object,tables:Array,draft:Object,busy:Boolean,canDesign:Boolean,extensions:Array,beforeChange:Function})
const emit=defineEmits(['changed','save','create'])
const route=useRoute(),router=useRouter(),panel=ref(null),selected=ref('')
const entries=computed(()=>[
 ...applicationFeatures.value.map(feature=>({...feature,group:feature.scope||'application'})),
 ...(props.extensions||designExtensions.value.filter(item=>!item.visibleFor||item.visibleFor(props.active))).filter(item=>item.featureMenu).map(item=>({...item,id:`${item.plugin}.${item.id}`,group:'form'})),
])
const current=computed(()=>entries.value.find(item=>item.id===selected.value))
const title=item=>translateUi(item.title||item.plugin)
async function discard(){if(await panel.value?.discard?.()===false)return false;return true}
defineExpose({discard})
watch([entries,()=>route.query.feature],()=>{selected.value=entries.value.some(item=>item.id===route.query.feature)?route.query.feature:entries.value.some(item=>item.id===selected.value)?selected.value:entries.value[0]?.id||''},{immediate:true})
async function choose(item){
 if(item.id===selected.value)return
 if(props.beforeChange){await props.beforeChange(item);return}
 if(!await discard())return
 await router.replace({path:route.path,query:{...route.query,feature:item.id}})
}
</script>
<template><section class="application-features-layout"><nav class="feature-navigation" :aria-label="$label('应用功能菜单')"><template v-for="(item,index) in entries" :key="item.id"><div v-if="index&&item.group!==entries[index-1].group" class="feature-menu-divider"/><button type="button" :data-tour="'feature-'+item.id" :class="{'is-active':selected===item.id}" :aria-current="selected===item.id?'page':undefined" @click="choose(item)"><v-icon :icon="item.icon||'mdi-puzzle-outline'" size="21"/><span>{{ title(item) }}</span></button></template></nav><section class="feature-content"><component v-if="current&&(current.group!=='form'||active)" :is="current.component" ref="panel" :key="`${current.id}-${active?.id||0}`" :project-id="projectId" :active="active" :tables="tables" :draft="draft" :busy="busy" :can-design="canDesign&&(current.group!=='form'||!active?.shared)" @changed="emit('changed')" @save="emit('save')"/><div v-else class="feature-empty"><p>{{ $label('请先在左侧选择表单') }}</p><v-btn v-if="canDesign&&current?.id==='platform.form-design'" color="primary" class="mt-4" data-tour="create-form" @click="emit('create')">{{ $label('新建表单') }}</v-btn></div></section></section></template>
<style scoped>.application-features-layout{display:flex;flex:1;height:100%;min-height:0;gap:20px;background:var(--bg)}.feature-navigation{width:220px;flex:none;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 0}.feature-navigation button{display:flex;align-items:center;gap:12px;width:100%;padding:18px 22px;text-align:left;font-size:14px;color:var(--text);border-left:3px solid transparent}.feature-navigation button:hover{background:var(--panel-soft)}.feature-navigation button.is-active{color:rgb(var(--v-theme-primary));border-left-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.055)}.feature-menu-divider{height:1px;margin:12px 20px;background:var(--line)}.feature-content{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px}.feature-content :deep(.plugin-boundary){display:flex;flex-direction:column;flex:1;min-height:0}.feature-content :deep(.design-panel){border:0;border-radius:0;flex:1;min-height:0;height:auto}.feature-content :deep(.design-panel-heading){padding:24px 28px}.feature-empty{padding:60px 24px;color:var(--muted);text-align:center}@media(max-width:1000px){.feature-navigation{width:170px}.feature-navigation button{padding:16px 12px;gap:8px}.application-features-layout{gap:12px}}@media(max-width:700px){.application-features-layout{flex-direction:column;gap:10px}.feature-navigation{display:flex;width:100%;padding:0;overflow-x:auto;flex-shrink:0}.feature-navigation button{width:auto;white-space:nowrap;flex:none;padding:13px 16px;border-left:0;border-bottom:2px solid transparent}.feature-navigation button.is-active{border-bottom-color:rgb(var(--v-theme-primary))}.feature-menu-divider{display:none}.feature-content{overflow:auto}}
</style>
