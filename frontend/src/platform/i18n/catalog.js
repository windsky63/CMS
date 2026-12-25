import { messages } from './messages.js'
import { platformMessages } from './platformMessages.js'
import { uiText } from './uiText.js'
import { extendedUiText } from './extendedUiText.js'

const aliases = {}
for (const source of [messages, platformMessages]) {
  for (const [key, text] of Object.entries(source['zh-CN'])) {
    if (typeof text === 'string' && typeof source['en-US'][key] === 'string') aliases[text] = source['en-US'][key]
  }
}
export const uiEnglish = Object.freeze({ ...aliases, ...uiText, ...extendedUiText })
