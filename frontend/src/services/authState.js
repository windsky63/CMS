import { ref } from 'vue'
import { fetchDashboardSession } from './dataDashboard'
export const authenticated = ref(false)
export const authReady = ref(false)
export async function refreshAuth() {
  try { authenticated.value = (await fetchDashboardSession()).authenticated === true }
  catch { authenticated.value = false }
  finally { authReady.value = true }
  return authenticated.value
}
