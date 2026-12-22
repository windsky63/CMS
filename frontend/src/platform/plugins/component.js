import {defineComponent,defineAsyncComponent,h,ref,markRaw} from 'vue'
import Boundary from './Boundary.vue'

export function pluginComponent(load, pluginId){
  const Async=defineAsyncComponent({loader:load,timeout:15000,errorComponent:{render:()=>h('span',{role:'alert'},'功能资源加载失败，请刷新页面重试')}})
  return markRaw(defineComponent({
    inheritAttrs:false,
    setup(_, {attrs,slots,expose}){
      const child=ref(null)
      expose({discard:()=>child.value?.discard?.()??true})
      return ()=>h(Boundary,{pluginId},()=>h(Async,{...attrs,ref:child},slots))
    },
  }))
}
