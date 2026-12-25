import { h, mergeProps, render } from 'vue'
import { VTooltip } from 'vuetify/components'
import { createDropdownTracker, createGuardedTooltip } from '../services/dropdownTooltips'

const tracker = createDropdownTracker()
export const DropdownAwareTooltip = createGuardedTooltip(VTooltip, tracker.blocked)

export const dropdownTooltips = {
  install(app) {
    tracker.start(document)
    app.onUnmount(() => tracker.stop())
  },
}

// The Vuetify directive imports its own VTooltip directly, so route both
// directive and component usages through the same interaction policy.
const tooltipHosts = new WeakMap()
function update(el, binding) {
  let host = tooltipHosts.get(el)
  if (!host) {
    host = document.createElement('span')
    el.appendChild(host)
    tooltipHosts.set(el, host)
  }
  const value = binding.value
  const options = value && typeof value === 'object' ? value : {}
  const text = options.text ?? (typeof value === 'string' ? value : undefined)
  const disabled = options.disabled || value === false || value === null || value === ''
  const node = h(DropdownAwareTooltip, mergeProps({
    activator: el,
    location: binding.arg?.replaceAll('-', ' '),
    text,
  }, options, { disabled: !!disabled }), { default: () => text ?? el.textContent })
  node.appContext = Object.assign({}, binding.instance.$.appContext, { provides: binding.instance.$.provides })
  render(node, host)
}
export const dropdownTooltipDirective = { mounted: update, updated: update, unmounted(el) {
  const host = tooltipHosts.get(el)
  if (host) { render(null, host); host.remove(); tooltipHosts.delete(el) }
} }
