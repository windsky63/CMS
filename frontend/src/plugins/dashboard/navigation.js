import { requestJson } from '../../api/http'
import { selectedProjectId } from '../../services/projectState'

export async function applicationDashboard(to) {
  const id = Number(to.query.project_id || selectedProjectId.value)
  if (!Number.isSafeInteger(id) || id < 1) return '/home'
  const destination = { path: `/apps/${id}` }
  try {
    const layout = await requestJson(`/projects/${id}/application/`)
    const flatten = nodes => nodes.flatMap(node => [node, ...flatten(node.children || [])])
    const pages = flatten(layout.nodes || []).filter(node => node.kind === 'dashboard')
    const page = pages.find(node => node.id === 'pipecloud-dashboard') || pages[0]
    if (page) destination.query = { page: page.id }
  } catch { /* The application page displays the actual access error. */ }
  return destination
}
