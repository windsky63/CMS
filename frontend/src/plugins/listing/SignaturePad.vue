<script setup>
import {ref} from 'vue'
defineProps({disabled:Boolean})
const model=defineModel()
const current=ref([]),pointer=ref(null)
function move(e){
 if(e.pointerId!==pointer.value||current.value.length>=2000)return
 const rect=e.currentTarget.getBoundingClientRect()
 const clamp=n=>Math.min(1000,Math.max(0,Math.round(n*1000)))
 current.value.push([clamp((e.clientX-rect.left)/rect.width),clamp((e.clientY-rect.top)/rect.height)])
}
function start(e){
 if(!e.isPrimary||e.button!==0)return
 e.currentTarget.setPointerCapture(e.pointerId)
 pointer.value=e.pointerId
 move(e)
}
function finish(e){
 if(e.pointerId!==pointer.value)return
 if(current.value.length>1)model.value=[...(model.value||[]),current.value]
 current.value=[];pointer.value=null
}
</script>
<template>
 <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" :class="{editable:!disabled}" @pointerdown="!disabled&&start($event)" @pointermove="move" @lostpointercapture="finish">
  <polyline v-for="(line,i) in [...(Array.isArray(model)?model:[]),current]" :key="i" :points="line.join(' ')" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linecap="round"/>
 </svg>
 <v-btn v-if="!disabled" size="small" variant="text" @click="model=null">{{ $label('清除签名') }}</v-btn>
</template>
<style scoped>svg{display:block;width:100%;max-width:360px;aspect-ratio:2;min-width:90px}.editable{touch-action:none;cursor:crosshair;border:1px solid var(--line)}</style>
