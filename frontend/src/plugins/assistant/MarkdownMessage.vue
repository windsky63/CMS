<script setup>
import {computed} from 'vue'
const props=defineProps({content:{type:String,default:''}})
const blocks=computed(()=>{
 const result=[];let code=null
 for(const line of props.content.split('\n')){
  if(line.startsWith('```')){if(code!==null){result.push({kind:'code',text:code.join('\n')});code=null}else code=[];continue}
  if(code!==null){code.push(line);continue}
  const heading=line.match(/^(#{1,4})\s+(.+)$/),list=line.match(/^\s*(?:[-*]|\d+[.)])\s+(.+)$/)
  result.push(heading?{kind:'heading',level:heading[1].length,text:heading[2]}:list?{kind:'list',text:list[1]}:{kind:'text',text:line})
 }
 if(code!==null)result.push({kind:'code',text:code.join('\n')})
 return result
})
const inline=text=>text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map(text=>text.startsWith('**')?{kind:'strong',text:text.slice(2,-2)}:text.startsWith('`')?{kind:'code',text:text.slice(1,-1)}:{kind:'span',text})
</script>
<template><div class="assistant-markdown"><template v-for="(block,index) in blocks" :key="index"><pre v-if="block.kind==='code'"><code>{{block.text}}</code></pre><component v-else :is="block.kind==='heading'?`h${Math.min(4,block.level+1)}`:'p'" :class="{'markdown-list':block.kind==='list'}"><component v-for="(part,partIndex) in inline(block.text)" :key="partIndex" :is="part.kind">{{part.text}}</component></component></template></div></template>
<style scoped>.assistant-markdown{white-space:normal;line-height:1.85}.assistant-markdown p{min-height:10px;margin:3px 0;white-space:pre-wrap}.assistant-markdown h2{font-size:19px;margin:14px 0 8px}.assistant-markdown h3,.assistant-markdown h4{font-size:16px;margin:10px 0 6px}.assistant-markdown pre{overflow:auto;white-space:pre;padding:12px;border-radius:8px;background:var(--panel-soft);font-size:12px}.assistant-markdown code{background:rgba(var(--v-theme-on-surface),.06);padding:2px 4px;border-radius:4px}.markdown-list{padding-left:16px;position:relative}.markdown-list:before{content:'•';position:absolute;left:0}</style>
