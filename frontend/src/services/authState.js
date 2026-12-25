import { ref } from 'vue'
import { requestJson, postJson } from '../api/http'
import { setSelectedProjectId } from './projectState'
import { createSessionCache } from './sessionCache.js'

export const authenticated = ref(false)
export const authReady = ref(false)
const endpoint = '/accounts/session/'
export const authError = ref('')
const session=createSessionCache(async()=>{
  try{const data=await requestJson(endpoint,{credentials:'include'});authError.value='';return data.authenticated===true}
  catch(error){authError.value=error.message;throw error}
},value=>{
  const expired=authReady.value&&authenticated.value&&!value
  authenticated.value=value;authReady.value=true
  if(expired&&typeof window!=='undefined')window.dispatchEvent(new Event('erp:auth-expired'))
})

export const refreshAuth = (force=false) => session.refresh(force)
function announce(){localStorage.setItem('erp.auth.change',JSON.stringify({at:Date.now(),authenticated:authenticated.value}))}
if(typeof window!=='undefined'){
 window.addEventListener('focus',()=>{refreshAuth(true).catch(()=>{})})
 window.addEventListener('storage',event=>{if(event.key==='erp.auth.change'){session.invalidate();refreshAuth(true).catch(()=>{})}})
 window.addEventListener('erp:unauthorized',()=>{
  const wasAuthenticated=authReady.value&&authenticated.value
  session.set(false)
  if(!wasAuthenticated)window.dispatchEvent(new Event('erp:auth-expired'))
 })
}

export async function signIn(username, password) {
  const session = await postJson(endpoint, { username, password }, { credentials: 'include' })
  setSelectedProjectId(null)
  setAuthenticated(session.authenticated === true)
}

export async function signUp(username, password, passwordConfirm) {
  const session = await postJson('/accounts/register/', { username, password, passwordConfirm }, { credentials: 'include' })
  setSelectedProjectId(null)
  setAuthenticated(session.authenticated === true)
}

export async function signOut() {
  await requestJson(endpoint, { method: 'DELETE', credentials: 'include' })
  setSelectedProjectId(null)
  setAuthenticated(false)
}
function setAuthenticated(value){authError.value='';session.set(value);announce()}
