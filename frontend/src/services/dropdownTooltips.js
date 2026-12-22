import { computed, defineComponent, h, ref } from 'vue'
import { tooltipsEnabled } from './interfaceSettings'

// Observe the actual menu state, including menus created internally by selects
// and autocomplete controls, and menus teleported outside the app root.
export function createDropdownTracker() {
  const blocked = ref(false)
  let observer
  return {
    blocked,
    start(document, Observer = MutationObserver) {
      observer?.disconnect()
      const update = () => {
        blocked.value = !!document.querySelector('.v-menu.v-overlay--active')
      }
      observer = new Observer(update)
      observer.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] })
      update()
    },
    stop() {
      observer?.disconnect()
      observer = null
      blocked.value = false
    },
  }
}

export function createGuardedTooltip(component, blocked) {
  return defineComponent({
    name: 'DropdownAwareTooltip',
    inheritAttrs: false,
    props: { disabled: Boolean },
    setup(props, { attrs, slots }) {
      const disabled = computed(() => props.disabled || blocked.value || !tooltipsEnabled.value)
      return () => h(component, { ...attrs, disabled: disabled.value }, slots)
    },
  })
}

