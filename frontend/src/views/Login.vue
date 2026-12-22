<script setup>
import {ref} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import {signIn,signUp} from '../services/authState'
const router=useRouter(),route=useRoute(),username=ref(''),password=ref(''),confirm=ref(''),registering=ref(false),busy=ref(false),error=ref('')
function changeMode(){registering.value=!registering.value;error.value='';password.value='';confirm.value=''}
async function submit(){if(busy.value)return;busy.value=true;error.value='';try{
  if(registering.value)await signUp(username.value,password.value,confirm.value)
  else await signIn(username.value,password.value)
  password.value='';confirm.value='';const target=route.query.redirect
  await router.replace(typeof target==='string'&&target.startsWith('/')&&!target.startsWith('//')&&!target.startsWith('/login')?target:'/home')
}catch(e){error.value=e.message}finally{busy.value=false}}
</script>
<template><main class="login-page"><v-card class="login-card" elevation="0"><div class="login-brand"><v-icon icon="mdi-pipe" color="primary" size="32"/><strong>CMS</strong></div><h1>{{registering?'注册账号':'登录系统'}}</h1><p>{{registering?'注册后即可登录，业务访问范围由管理员配置。':'登录后进入应用工作台'}}</p><v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{error}}</v-alert><form @submit.prevent="submit"><label for="login-user">用户名</label><v-text-field id="login-user" v-model="username" placeholder="输入用户名" autocomplete="username" aria-label="用户名" hide-details :disabled="busy"/><label for="login-password">密码</label><v-text-field id="login-password" v-model="password" placeholder="输入密码" type="password" :autocomplete="registering?'new-password':'current-password'" aria-label="密码" hide-details :disabled="busy"/><template v-if="registering"><label for="register-confirm">确认密码</label><v-text-field id="register-confirm" v-model="confirm" type="password" autocomplete="new-password" aria-label="确认密码" placeholder="再次输入密码" hide-details :disabled="busy"/></template><v-btn type="submit" color="primary" block :loading="busy" :disabled="!username.trim()||!password||(registering&&!confirm)">{{registering?'注册并登录':'登录'}}</v-btn></form><v-btn variant="text" color="primary" block class="mt-3" :disabled="busy" @click="changeMode">{{registering?'已有账号，返回登录':'没有账号？注册账号'}}</v-btn></v-card></main></template>
<style scoped>.login-page{min-height:100dvh;display:grid;place-items:center;background:var(--soft);padding:24px}.login-card{width:100%;max-width:420px;padding:32px;border:1px solid var(--line);background:var(--panel);border-radius:8px}.login-brand{display:flex;align-items:center;gap:10px;font-size:23px;margin-bottom:28px}h1{font-size:21px;margin-bottom:8px}p{color:var(--muted);font-size:13px;margin-bottom:24px}form{display:grid;gap:10px}label{font-size:13px;margin-top:6px}form>.v-btn{margin-top:18px}.login-card :deep(.v-field__input){min-height:40px;padding:10px}</style>
