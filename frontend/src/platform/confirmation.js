import { onScopeDispose, shallowRef } from 'vue'

export const activeConfirmation = shallowRef(null)
const queue = []
const defaults = {title:'确定退出编辑？',text:'退出后将放弃本次编辑的内容',confirmText:'确定',cancelText:'取消',color:'primary',icon:'mdi-alert-circle'}
function activateNext() { activeConfirmation.value = queue.shift() || null }
export function finishConfirmation(value) {
  const request = activeConfirmation.value
  if (!request) return
  activeConfirmation.value = null
  request.resolve(value === true)
  activateNext()
}
function cancelOwner(owner) {
  for (let index=queue.length-1;index>=0;index--) if(queue[index].owner===owner) queue.splice(index,1)[0].resolve(false)
  if(activeConfirmation.value?.owner===owner) finishConfirmation(false)
}
export function useConfirmation() {
  const owner = Symbol('confirmation')
  onScopeDispose(() => cancelOwner(owner))
  let pending
  return options => {
    if (pending) return pending
    pending = new Promise(resolve => {
      const request = {...defaults,...options,owner,resolve}
      if(activeConfirmation.value) queue.push(request)
      else activeConfirmation.value = request
    }).finally(() => { pending=null })
    return pending
  }
}
