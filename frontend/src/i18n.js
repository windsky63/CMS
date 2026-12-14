import {createI18n} from 'vue-i18n'
export const i18n=createI18n({legacy:false,locale:'zh',fallbackLocale:'zh',messages:{zh:{apiNetworkError:'网络连接失败，请重试',apiStatusError:'请求失败（{status}）',projectRequired:'请先选择应用',moreInfo:'更多信息'}}})
