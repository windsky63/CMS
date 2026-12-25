<script setup>
import { useRoute,useRouter } from 'vue-router'
import { refreshAuth } from '../services/authState'
import { ref,onMounted,onBeforeUnmount } from 'vue'
const route=useRoute(),router=useRouter(),busy=ref(false),error=ref('')
let disposed=false
async function retry(){if(busy.value||disposed||route.path!=='/connection-error')return;busy.value=true;error.value='';try{await refreshAuth(true);if(disposed||route.path!=='/connection-error')return;const target=route.query.redirect;await router.replace(typeof target==='string'&&target.startsWith('/')&&!target.startsWith('//')&&!/[\\\u0000-\u001f]/.test(target)&&!target.startsWith('/connection-error')?target:'/home')}catch(cause){if(!disposed)error.value=cause.message}finally{busy.value=false}}
onMounted(()=>{retry();window.addEventListener('online',retry);window.addEventListener('focus',retry)})
onBeforeUnmount(()=>{disposed=true;window.removeEventListener('online',retry);window.removeEventListener('focus',retry)})
</script>
<template><v-container class="py-12" style="max-width:640px"><v-card :title="$label(&quot;暂时无法连接服务器&quot;)"><v-card-text> {{ $label("登录状态暂时无法确认，请检查网络后重试。") }} <v-alert v-if="error" type="error" class="mt-4">{{$label(error)}}</v-alert></v-card-text><v-card-actions><v-btn color="primary" :loading="busy" @click="retry"> {{ $label("重试连接") }} </v-btn></v-card-actions></v-card></v-container></template>
