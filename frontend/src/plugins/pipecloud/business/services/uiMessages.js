import { showNotice } from '../../../../platform/feedback'

export function publishUiMessage(key, type, text) {
  showNotice(type, text)
}
