import { createApp } from 'vue'
import './style.css'
import './styles/dialogs.css'
import App from './App.vue'
import InfoTooltip from './components/InfoTooltip.vue'
import { i18n,translateUi,translateOptions } from './i18n'
import { vuetify } from './plugins/vuetify'
import router from './router'
import { dropdownTooltips } from './plugins/dropdownTooltips'

// 应用入口只负责组装插件；各插件的具体配置位于对应目录。
const app=createApp(App)
app.config.globalProperties.$label=translateUi
app.config.globalProperties.$uiOptions=translateOptions
app.component('InfoTooltip', InfoTooltip).use(i18n).use(vuetify).use(dropdownTooltips).use(router).mount('#app')
