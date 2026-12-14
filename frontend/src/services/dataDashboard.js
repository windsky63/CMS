import {requestJson} from '../api/http'
export function configureDataDashboard(projectId,prompt=''){sessionStorage.setItem('erp.aiPrompt',prompt);window.location.assign('/ai')}
export const fetchDashboardSession = () => requestJson('/assistant/dashboard-session/', { credentials: 'include' })
export async function changeDashboardSession(username, password, logout = false) {
  const { token } = await requestJson('/assistant/csrf/', { credentials: 'include' })
  return requestJson('/assistant/dashboard-session/', {
    method: logout ? 'DELETE' : 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
    ...(logout ? {} : { body: JSON.stringify({ username, password }) }),
  })
}
