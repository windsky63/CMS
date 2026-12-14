import {ref} from 'vue'
import {i18n} from '../i18n'
export const tooltipsEnabled=ref(true)
export const t=(...args)=>i18n.global.t(...args)
