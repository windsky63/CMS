import { ref } from 'vue'
import { requestJson, postJson } from '../api/http'
import { setSelectedProjectId } from './projectState'

export const authenticated = ref(false)
export const authReady = ref(false)
const endpoint = '/accounts/session/'

export async function refreshAuth() {
  try { authenticated.value = (await requestJson(endpoint, { credentials: 'include' })).authenticated === true }
  catch { authenticated.value = false }
  finally { authReady.value = true }
  return authenticated.value
}

export async function signIn(username, password) {
  const session = await postJson(endpoint, { username, password }, { credentials: 'include' })
  setSelectedProjectId(null)
  authenticated.value = session.authenticated === true
}

export async function signUp(username, password, passwordConfirm) {
  const session = await postJson('/accounts/register/', { username, password, passwordConfirm }, { credentials: 'include' })
  setSelectedProjectId(null)
  authenticated.value = session.authenticated === true
}

export async function signOut() {
  await requestJson(endpoint, { method: 'DELETE', credentials: 'include' })
  setSelectedProjectId(null)
  authenticated.value = false
}
