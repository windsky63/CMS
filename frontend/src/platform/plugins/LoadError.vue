<script setup>
import { pluginLoadError,loadPlugins } from './registry'
import { onMounted,onBeforeUnmount,ref } from 'vue'
import { useRoute,useRouter } from 'vue-router'
const route=useRoute(),router=useRouter(),busy=ref(false)
let disposed=false
async function recover(){
 if(disposed||busy.value||route.path!=='/plugin-error')return
 busy.value=true
 try{
  await loadPlugins()
  if(disposed||route.path!=='/plugin-error')return
  const target=route.query.redirect
  await router.replace(typeof target==='string'&&target.startsWith('/')&&!target.startsWith('//')&&!/[\\\u0000-\u001f]/.test(target)&&!target.startsWith('/plugin-error')&&!target.startsWith('/connection-error')?target:'/home')
 }catch{/* The registry exposes the current failure for display. */}finally{busy.value=false}
}
onMounted(()=>{recover();window.addEventListener('online',recover)})
onBeforeUnmount(()=>{disposed=true;window.removeEventListener('online',recover)})
function reload(){window.location.reload()}
</script>
<template><v-card :title="$label(&quot;功能加载失败&quot;)"><v-card-text>{{pluginLoadError||$label("请刷新页面重试")}}</v-card-text><v-card-actions><v-btn :loading="busy" @click="reload"> {{ $label("刷新页面") }} </v-btn></v-card-actions></v-card></template>
