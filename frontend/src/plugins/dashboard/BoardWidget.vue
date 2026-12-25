<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import WidgetContent from './WidgetContent.vue'
import WidgetTitle from './WidgetTitle.vue'
import {widgetStyle} from './layout'
import {flattenWidgets} from './containers'
const props=defineProps({item:Object,nested:Boolean,resultFor:Function,isPending:Function,panels:Array,tables:Array,projectId:[String,Number],busy:Boolean,editing:Boolean,full:Boolean,fullWidget:String,selected:String,drag:Object,drop:Object,refreshKey:Number,remaining:Number})
const emit=defineEmits(['select','copy','remove','fullscreen','drag-start','drag-end','drag-over','drop-widget','slot-over','drop-slot','drill','rename','resize','columns'])
const forwarded=Object.fromEntries(['select','copy','remove','fullscreen','drag-start','drag-end','drag-over','drop-widget','slot-over','drop-slot','drill','rename','resize','columns'].map(name=>[name,(...args)=>emit(name,...args)]))
const shared=computed(()=>({resultFor:props.resultFor,isPending:props.isPending,panels:props.panels,tables:props.tables,projectId:props.projectId,busy:props.busy,editing:props.editing,full:props.full,fullWidget:props.fullWidget,selected:props.selected,drag:props.drag,drop:props.drop,refreshKey:props.refreshKey,remaining:props.remaining}))
const card=ref(null),resizing=ref(null)
const editable=computed(()=>props.editing&&!props.full&&!props.busy)
const clampHeight=value=>Math.max(80,Math.min(1200,Math.round(value)))
function startResize(event){
 if(!editable.value||props.nested||event.button!==0)return
 emit('select',props.item.id)
 const element=card.value?.$el
 if(!element)return
 const handle=event.currentTarget
 handle.focus({preventScroll:true});handle.setPointerCapture(event.pointerId)
 resizing.value={pointer:event.pointerId,y:event.clientY,start:element.getBoundingClientRect().height,original:props.item.height,wasFixed:props.item.fixed_height,handle}
}
function resize(event){
 const state=resizing.value
 if(!state||event.pointerId!==state.pointer||!editable.value)return
 emit('resize',props.item.id,{height:clampHeight(state.start+event.clientY-state.y),fixed:true})
}
function stopResize(cancel=false){
 const state=resizing.value
 if(!state)return
 resizing.value=null
 if(cancel&&editable.value)emit('resize',props.item.id,{height:state.original,fixed:state.wasFixed})
 if(state.handle.hasPointerCapture(state.pointer))state.handle.releasePointerCapture(state.pointer)
}
function resizeKey(event){
 if(event.key==='Escape'){event.preventDefault();event.stopPropagation();stopResize(true);return}
 if(!editable.value||!['ArrowUp','ArrowDown'].includes(event.key))return
 event.preventDefault();event.stopPropagation()
 const height=card.value?.$el?.getBoundingClientRect().height||props.item.height
 emit('resize',props.item.id,{height:clampHeight(height+(event.key==='ArrowDown'?10:-10)),fixed:true})
}
watch(editable,value=>{if(!value)stopResize()})
onBeforeUnmount(()=>stopResize())
function dragOver(event){if(!props.nested)emit('drag-over',event,props.item)}
function dropWidget(event){if(!props.nested){event.preventDefault();event.stopPropagation();emit('drop-widget',event,props.item)}}
</script>
<template>
 <v-card ref="card" variant="outlined" :ripple="false" class="board-widget" :inert="busy||undefined" :aria-busy="busy" :class="{selected:editing&&selected===item.id,'is-dragged':drag?.id===item.id,['drop-'+drop?.position]:drop?.id===item.id,'layout-widget':item.kind==='layout','layout-view':item.kind==='layout'&&!editing,'has-fixed-height':item.fixed_height,'is-resizing':!!resizing}" :data-widget-id="item.id" :style="nested?{minHeight:`${item.height||160}px`}:widgetStyle(item)" @click.stop="editing&&emit('select',item.id)" @dragover="dragOver" @drop="dropWidget">
  <div v-if="item.kind!=='layout'||editing&&!full" class="widget-heading">
   <button v-if="editing&&!full" class="widget-drag" type="button" draggable="true" :disabled="busy" :aria-label="$label('拖动组件')" v-tooltip:bottom="$label('拖动组件')" @dragstart="emit('drag-start',$event,item)" @dragend="emit('drag-end')"><v-icon icon="mdi-drag" size="20"/></button>
   <WidgetTitle :item="item" :editable="editing&&!full" :disabled="busy" @activate="emit('select',item.id)" @rename="(id,title)=>emit('rename',id,title)"/><v-spacer/>
   <template v-if="editing&&!full">
    <template v-if="item.kind==='layout'">
     <v-btn icon="mdi-table-column-plus-after" size="x-small" variant="text" :aria-label="$label('增加一列')" v-tooltip:bottom="$label('增加一列')" :disabled="busy||item.columns>=4" @click.stop="emit('columns',item.id,item.columns+1)"/>
     <v-btn icon="mdi-table-column-remove" size="x-small" variant="text" :aria-label="$label('减少一列')" v-tooltip:bottom="$label('减少一列')" :disabled="busy||item.columns<=1" @click.stop="emit('columns',item.id,item.columns-1)"/>
    </template>
    <v-btn icon="mdi-content-copy" size="x-small" variant="text" :aria-label="$label('复制组件')" v-tooltip:bottom="$label('复制组件')" :disabled="busy||remaining<flattenWidgets([item]).length" @click.stop="emit('copy',item)"/>
    <v-btn icon="mdi-trash-can-outline" size="x-small" variant="text" color="error" :aria-label="$label('删除组件')" v-tooltip:bottom="$label(item.kind==='layout'?'移除容器，内容移回画布':'删除组件')" :disabled="busy" @click.stop="emit('remove',item)"/>
   </template>
   <v-btn v-if="!fullWidget" icon="mdi-fullscreen" size="x-small" variant="text" :aria-label="$label('组件全屏')" v-tooltip:bottom="$label('组件全屏')" @click.stop="emit('fullscreen',item)"/>
  </div>
  <div class="widget-body">
  <div v-if="item.kind==='layout'" class="layout-grid" :style="{'--layout-columns':item.columns}">
   <div v-for="(child,index) in item.children" :key="index" class="layout-slot" :data-layout-id="item.id" :data-slot-index="index" :class="{'slot-target':drop?.layoutId===item.id&&drop?.slot===index,'slot-empty':!child}" @dragover.stop.prevent="emit('slot-over',$event,item,index)" @drop.stop.prevent="emit('drop-slot',$event,item,index)">
    <BoardWidget v-if="child" :key="child.id" :item="child" nested v-bind="shared" v-on="forwarded"/>
    <div v-else-if="editing" class="slot-placeholder"><v-icon icon="mdi-plus" size="26"/><span>{{ $label('拖入组件 · 第 {column} 列',{column:index+1}) }}</span></div>
   </div>
  </div>
  <v-alert v-else-if="resultFor(item)?.error" type="info" variant="tonal">{{$label(resultFor(item).error)}}</v-alert>
  <WidgetContent v-else :item="item" :result="resultFor(item)?.result" :pending="isPending(item)" :panels="panels" :tables="tables" :project-id="projectId" :busy="busy" :refresh-key="refreshKey" @drill="row=>emit('drill',item,row)"/>
  </div>
  <div v-if="editing&&!full&&!nested" class="widget-resize-handle" role="separator" aria-orientation="horizontal" :aria-label="$label('调整组件高度')" :aria-valuemin="80" :aria-valuemax="1200" :aria-valuenow="item.height" :tabindex="busy?-1:0" v-tooltip:bottom="$label('拖动调整高度')" @pointerdown.stop.prevent="startResize" @pointermove.stop="resize" @pointerup.stop="stopResize()" @pointercancel.stop="stopResize(true)" @lostpointercapture="stopResize(true)" @keydown="resizeKey" @click.stop @dragstart.stop.prevent><span/></div>
 </v-card>
</template>
<style scoped>
.board-widget{border-color:var(--line);position:relative;min-width:0;padding:14px;display:flex;flex-direction:column;background:var(--panel);overflow:visible}.board-widget.selected{outline:2px solid rgb(var(--v-theme-primary));outline-offset:-1px}.widget-heading{display:flex;align-items:center;gap:6px;min-height:28px;margin-bottom:10px}.widget-heading h3{font-size:15px;overflow-wrap:anywhere}.widget-drag{color:var(--muted);cursor:grab;display:flex;align-items:center}.board-widget.is-dragged{opacity:.5}.board-widget[class*="drop-"]:after{content:'';position:absolute;background:rgb(var(--v-theme-primary));border-radius:3px;pointer-events:none;z-index:2}.board-widget.drop-before:after{left:-10px;top:0;bottom:0;width:3px}.board-widget.drop-after:after{right:-10px;top:0;bottom:0;width:3px}.board-widget.drop-above:after{top:-10px;left:0;right:0;height:3px}.board-widget.drop-below:after{bottom:-10px;left:0;right:0;height:3px}.layout-grid{display:grid;grid-template-columns:repeat(var(--layout-columns),minmax(0,1fr));gap:16px;flex:1;min-width:0}.layout-slot{min-width:0;display:flex;flex-direction:column;border-radius:6px}.layout-slot>.board-widget{flex:1;grid-column:auto!important}.layout-view{padding:0;border:0;background:transparent}.slot-empty{min-height:100px}.slot-placeholder{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;border:1px dashed var(--line);border-radius:6px;flex:1;color:var(--muted);font-size:12px}.slot-target{outline:2px solid rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.05)}@media(max-width:800px){.layout-grid{grid-template-columns:minmax(0,1fr)}}
</style>
<style scoped>
@media(max-width:800px){
 .layout-widget.has-fixed-height{height:auto!important;min-height:0!important;overflow:visible}
 .layout-widget.has-fixed-height>.widget-body{overflow:visible}
 .layout-widget.has-fixed-height>.widget-body>.layout-grid{grid-template-rows:none;grid-auto-rows:auto}
 .layout-widget.has-fixed-height .layout-grid>.layout-slot{min-height:100px;overflow:visible}
 .layout-widget.has-fixed-height .layout-grid>.layout-slot>.board-widget{height:auto!important;min-height:160px!important;overflow:visible}
 .layout-widget.has-fixed-height :deep(.metric-chart){min-height:260px}
 .layout-widget>.widget-resize-handle{display:none}
}
</style>
<style scoped>
.widget-body{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0}.has-fixed-height{overflow:hidden}.has-fixed-height>.widget-body{overflow:auto}.has-fixed-height>.widget-body>.layout-grid{min-height:0;grid-template-rows:minmax(0,1fr)}.has-fixed-height .layout-grid>.layout-slot{min-height:0;overflow:hidden}.has-fixed-height .layout-grid>.layout-slot>.board-widget{min-height:0!important;height:100%!important;overflow:hidden}.has-fixed-height .layout-grid>.layout-slot>.board-widget :deep(.widget-body){overflow:auto}.has-fixed-height :deep(.metric-chart){min-height:80px}.has-fixed-height.layout-view{padding:0}.widget-resize-handle{position:absolute;bottom:0;left:calc(50% - 24px);width:48px;height:12px;display:flex;align-items:center;justify-content:center;cursor:ns-resize;touch-action:none;z-index:3}.widget-resize-handle>span{display:block;width:28px;height:3px;background:var(--line);border-radius:3px;pointer-events:none}.widget-resize-handle:hover>span,.widget-resize-handle:focus-visible>span,.is-resizing>.widget-resize-handle>span{background:rgb(var(--v-theme-primary))}.widget-resize-handle:focus-visible{outline:2px solid rgb(var(--v-theme-primary));outline-offset:1px}.is-resizing{user-select:none}
</style>
