<script setup>
import { computed, ref } from 'vue'
import { applicationColors } from '../platform/applicationColors'

const props=defineProps({disabled:Boolean,automatic:{type:String,default:'#E8F0FF'}})
const color=defineModel({type:String,default:''})
const custom=ref(false)
const picker=computed({get:()=>color.value||props.automatic,set:value=>{if(typeof value==='string'&&/^#[0-9a-f]{6}$/i.test(value))color.value=value.toUpperCase()}})
</script>
<template>
  <fieldset class="application-colors">
    <legend> {{ $label("图标底色") }} </legend>
    <div class="color-presets">
      <button v-for="preset in applicationColors" :key="preset.value" type="button" :style="{backgroundColor:preset.value}" :disabled="disabled" :class="{chosen:color===preset.value}" :aria-label="$label(&quot;预设底色 {p0}&quot;,{p0:(preset.name)})" :aria-pressed="color===preset.value" @click="color=preset.value"><v-icon v-if="color===preset.value" icon="mdi-check" size="18"/><v-tooltip activator="parent" :text="preset.name" location="top"/></button>
    </div>
    <div class="color-actions"><v-btn size="small" variant="text" :disabled="disabled" :aria-pressed="!color" @click="color=''"> {{ $label("自动配色") }} </v-btn><v-btn size="small" variant="text" prepend-icon="mdi-palette-outline" :disabled="disabled" :aria-expanded="custom" @click="custom=!custom"> {{ $label("自定义 RGB") }} </v-btn><span v-if="color" class="color-value">{{color}}</span></div>
    <v-expand-transition><div v-if="custom" class="color-custom"><v-color-picker v-model="picker" mode="rgb" :modes="['rgb']" hide-mode-switch width="100%" :disabled="disabled" elevation="0" :aria-label="$label(&quot;自定义 RGB 调色盘&quot;)"/></div></v-expand-transition>
  </fieldset>
</template>
<style scoped>
.application-colors{border:0;min-width:0;margin:0 0 20px;padding:0}.application-colors legend{font-size:14px;font-weight:600;margin-bottom:12px;color:var(--strong)}
.color-presets{display:flex;gap:10px;flex-wrap:wrap;padding:3px}.color-presets button{width:30px;height:30px;display:grid;place-items:center;border:1px solid rgba(15,23,42,.12);border-radius:7px;color:#334155}.color-presets button.chosen{outline:2px solid rgb(var(--v-theme-primary));outline-offset:2px}
.color-actions{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:12px}.color-value{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}.color-custom{margin-top:8px;border:1px solid var(--line);border-radius:8px;overflow:hidden}.color-custom :deep(.v-color-picker-edit__input){min-width:0}
</style>
