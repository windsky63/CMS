import { useRoute as realRoute, useRouter as realRouter } from 'vue-router'
import { onBeforeRouteLeave as beforeLeave, onBeforeRouteUpdate as beforeUpdate } from 'vue-router'
import { isDiscardingPreview } from '../../../platform/requestTransport'
export const onBeforeRouteLeave = guard => beforeLeave((...args) => isDiscardingPreview() ? true : guard(...args))
export const onBeforeRouteUpdate = guard => beforeUpdate((...args) => isDiscardingPreview() ? true : guard(...args))
export function useRoute() {
  const route = realRoute()
  return new Proxy(route, { get(target, key) { const value = target[key]; return key === 'name' && typeof value === 'string' ? value.replace(/^pipecloud-/, '') : value } })
}
export function useRouter() {
  const router = realRouter()
  const resolve = target => typeof target === 'object' && target.name && !String(target.name).startsWith('pipecloud-') ? { ...target, name: `pipecloud-${target.name}` } : target
  return new Proxy(router, { get(target, key) { return ['push', 'replace', 'resolve'].includes(key) ? location => target[key](resolve(location)) : target[key] } })
}
