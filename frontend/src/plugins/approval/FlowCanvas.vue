<script setup>
import { computed, ref, useId, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
const props=defineProps({nodes:Array})
const palette=[
 {kind:'approval',name:'审批节点',icon:'mdi-account-check-outline',description:'指定人员或部门负责人处理，支持会签、或签、条件及写回。'},
 {kind:'cc',name:'抄送节点',icon:'mdi-send-outline',description:'通知指定人员查阅，不阻塞后续流转。'},
 {kind:'subprocess',name:'子流程',icon:'mdi-file-tree-outline',description:'执行内部审批或抄送步骤，完成后继续父流程。'},
 {kind:'join',name:'汇合点',icon:'mdi-source-merge',description:'并行派发组内审批，全部节点通过后才能进入下一步。'},
]
const selected=ref(0), viewport=ref(null), zoom=ref(1), pan=ref({x:30,y:24}), gesture=ref(null), space=ref(false)
let resizeObserver
onMounted(()=>{
 resizeObserver=new ResizeObserver(()=>fit())
 resizeObserver.observe(viewport.value)
})
onBeforeUnmount(()=>resizeObserver?.disconnect())
watch(()=>props.nodes.length,()=>nextTick(()=>{if(viewport.value)fit()}))
const marker=useId(), undoStack=ref([]), redoStack=ref([]), paletteDrag=ref(null)
const start=ref({x:160,y:30}), end=ref({x:160,y:170})
const clone=value=>JSON.parse(JSON.stringify(value))
const canvas=computed(()=>props.nodes[0]?.canvas || {start:start.value,end:end.value})
const items=computed(()=>[
 {id:'start',index:-1,name:'开始',kind:'start',...canvas.value.start},
 ...props.nodes.map((node,index)=>({id:'node-'+index,index,name:node.name,kind:node.kind,height:['join','subprocess'].includes(node.kind)?96:64,children:node.children,x:node.diagram?.x??160,y:node.diagram?.y??170+index*140})),
 {id:'end',index:-2,name:'结束',kind:'end',x:canvas.value.end?.x??160,y:props.nodes[0]?.canvas?.end?.y??170+props.nodes.length*140},
])
const edges=computed(()=>items.value.slice(0,-1).map((from,i)=>{
 const to=items.value[i+1],sx=from.x+90,sy=from.y+(from.height||64),tx=to.x+90,ty=to.y
 const bend=Math.max(45,Math.abs(ty-sy)/2)
 return {id:from.id,path:`M ${sx} ${sy} C ${sx} ${sy+bend} ${tx} ${ty-bend} ${tx} ${ty}`}
}))
function snapshot(){return {nodes:clone(props.nodes),start:clone(start.value),end:clone(end.value)}}
function remember(){undoStack.value.push(snapshot());if(undoStack.value.length>50)undoStack.value.shift();redoStack.value=[]}
function restore(state){props.nodes.splice(0,props.nodes.length,...state.nodes);start.value=state.start;end.value=state.end;selected.value=Math.min(selected.value,props.nodes.length-1)}
function undo(){if(!undoStack.value.length)return;redoStack.value.push(snapshot());restore(undoStack.value.pop())}
function redo(){if(!redoStack.value.length)return;undoStack.value.push(snapshot());restore(redoStack.value.pop())}
function initialize(){
 const points=items.value
 props.nodes.forEach((node,i)=>{node.diagram={x:points[i+1].x,y:points[i+1].y}})
 start.value={x:points[0].x,y:points[0].y};end.value={x:points.at(-1).x,y:points.at(-1).y}
 saveEndpoints()
}
function saveEndpoints(){
 props.nodes.forEach(node=>{delete node.canvas})
 if(props.nodes.length)props.nodes[0].canvas={start:clone(start.value),end:clone(end.value)}
}
function select(item){selected.value=item.index}
function down(event,item){
 if(event.button!==0&&event.button!==1)return
 event.preventDefault();viewport.value.focus();viewport.value.setPointerCapture(event.pointerId)
 if(item&&!space.value&&event.button===0){remember();initialize();select(item);gesture.value={type:'node',index:item.index,x:event.clientX,y:event.clientY,point:{x:item.x,y:item.y}}}
 else gesture.value={type:'pan',x:event.clientX,y:event.clientY,point:{...pan.value}}
}
function move(event){
 const active=gesture.value;if(!active)return
 const dx=event.clientX-active.x,dy=event.clientY-active.y
 if(active.type==='pan'){pan.value={x:active.point.x+dx,y:active.point.y+dy};return}
 const point={x:Math.max(-9000,Math.min(9000,Math.round((active.point.x+dx/zoom.value)/8)*8)),y:Math.max(-9000,Math.min(9000,Math.round((active.point.y+dy/zoom.value)/8)*8))}
 if(active.index===-1)start.value=point
 else if(active.index===-2)end.value=point
 else if(props.nodes[active.index])props.nodes[active.index].diagram=point
 saveEndpoints()
}
function up(){gesture.value=null}
function world(event){const box=viewport.value.getBoundingClientRect();return {x:(event.clientX-box.left-pan.value.x)/zoom.value,y:(event.clientY-box.top-pan.value.y)/zoom.value}}
function scale(value,event){
 const next=Math.max(.3,Math.min(2,value)),box=viewport.value?.getBoundingClientRect()
 if(!box)return
 const client=event||{clientX:box.left+box.width/2,clientY:box.top+box.height/2},point=world(client)
 pan.value={x:client.clientX-box.left-point.x*next,y:client.clientY-box.top-point.y*next};zoom.value=next
}
function fit(){
 const box=viewport.value.getBoundingClientRect(),xs=items.value.map(n=>n.x),ys=items.value.map(n=>n.y)
 const left=Math.min(...xs),top=Math.min(...ys),width=Math.max(...xs)-left+180,height=Math.max(...ys)-top+64
 zoom.value=Math.max(.3,Math.min(1.5,(box.width-64)/width,(box.height-64)/height))
 pan.value={x:(box.width-width*zoom.value)/2-left*zoom.value,y:(box.height-height*zoom.value)/2-top*zoom.value}
}
function arrange(){remember();props.nodes.forEach((node,i)=>node.diagram={x:160,y:170+i*140});start.value={x:160,y:30};end.value={x:160,y:170+props.nodes.length*140};saveEndpoints();fit()}
function add(kind,point){
 if(props.nodes.length>=20)return
 remember();initialize()
 const node={name:palette.find(item=>item.kind===kind).name,kind,mode:'all',users:[],diagram:point||{x:160,y:170+props.nodes.length*140}}
 if(kind==='subprocess')node.children=[{name:'内部审批',kind:'approval',mode:'all',users:[]}]
 if(kind==='join')node.children=[1,2].map(index=>({name:'并行审批 '+index,kind:'approval',mode:'all',users:[]}))
 props.nodes.push(node)
 selected.value=props.nodes.length-1;end.value.y=Math.max(end.value.y,props.nodes.at(-1).diagram.y+140);saveEndpoints()
}
function startPalette(event,kind){paletteDrag.value=kind;event.dataTransfer.clearData();event.dataTransfer.setData('application/x-erp-flow-node',kind)}
function drop(event){if(paletteDrag.value)add(paletteDrag.value,world(event));paletteDrag.value=null}
function remove(){if(selected.value<0||!props.nodes[selected.value])return;remember();initialize();props.nodes.splice(selected.value,1);saveEndpoints();selected.value=Math.min(selected.value,props.nodes.length-1)}
function duplicate(){if(selected.value<0||props.nodes.length>=20)return;remember();initialize();const node=clone(props.nodes[selected.value]);delete node.canvas;node.name+=' 副本';node.diagram.x+=40;node.diagram.y+=40;props.nodes.splice(selected.value+1,0,node);selected.value++;saveEndpoints()}
function reorder(delta){const index=selected.value,target=index+delta;if(index<0||target<0||target>=props.nodes.length)return;remember();initialize();props.nodes.splice(target,0,props.nodes.splice(index,1)[0]);selected.value=target;saveEndpoints()}
function key(event){
 if(event.target.closest('input,textarea,[contenteditable="true"]'))return
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();event.shiftKey?redo():undo();return}
 if(event.key===' '){space.value=true;event.preventDefault()}
 if(event.key==='Escape'){gesture.value=null;selected.value=-3}
 if(event.key==='Delete'||event.key==='Backspace'){event.preventDefault();remove()}
 const direction={ArrowLeft:[-8,0],ArrowRight:[8,0],ArrowUp:[0,-8],ArrowDown:[0,8]}[event.key]
 if(direction){event.preventDefault();const item=items.value.find(n=>n.index===selected.value);if(!item)return;remember();initialize();const point={x:item.x+direction[0],y:item.y+direction[1]};if(item.index===-1)start.value=point;else if(item.index===-2)end.value=point;else props.nodes[item.index].diagram=point;saveEndpoints()}
}
</script>
<template>
 <div class="flow-designer">
  <div class="canvas-tools">
   <v-tooltip v-for="tool in [
    {name:'撤销',icon:'mdi-undo',run:undo,disabled:!undoStack.length},
    {name:'重做',icon:'mdi-redo',run:redo,disabled:!redoStack.length},
    {name:'缩小',icon:'mdi-magnify-minus-outline',run:()=>scale(zoom-.1)},
    {name:'放大',icon:'mdi-magnify-plus-outline',run:()=>scale(zoom+.1)},
    {name:'适应视图',icon:'mdi-fit-to-screen-outline',run:fit},
    {name:'自动排版',icon:'mdi-format-vertical-align-center',run:arrange},
    ...selected>=0?[
     {name:'前移',icon:'mdi-arrow-up',run:()=>reorder(-1),disabled:selected===0},
     {name:'后移',icon:'mdi-arrow-down',run:()=>reorder(1),disabled:selected===nodes.length-1},
     {name:'复制节点',icon:'mdi-content-copy',run:duplicate},
     {name:'删除节点',icon:'mdi-delete-outline',run:remove}
    ]:[]
   ]" :key="tool.name" :text="tool.name" location="bottom">
    <template #activator="{props:tip}"><span v-bind="tip"><v-btn :icon="tool.icon" :aria-label="tool.name" :disabled="tool.disabled" size="small" variant="text" @click="tool.run"/></span></template>
   </v-tooltip>
   <v-tooltip location="bottom" max-width="360" :text="$label(&quot;拖动节点调整位置，拖动空白平移，滚轮缩放。方向键微调，Delete 删除，Ctrl+Z 撤销。位置仅影响排版，执行顺序在工具栏调整。&quot;)">
    <template #activator="{props:tip}"><v-btn v-bind="tip" icon="mdi-help-circle-outline" :aria-label="$label(&quot;画布操作说明&quot;)" size="small" variant="text"/></template>
   </v-tooltip>
  </div>
  <aside class="flow-palette"><strong>{{ $label("节点") }}</strong>
   <v-tooltip v-for="item in palette" :key="item.kind" location="right" :text="item.description" max-width="280">
    <template #activator="{props:tip}"><button v-bind="tip" draggable="true" @dragstart="startPalette($event,item.kind)" @dragend="paletteDrag=null" @click="add(item.kind)"><v-icon :icon="item.icon"/>{{item.name}}</button></template>
   </v-tooltip>
  </aside>
  <div ref="viewport" class="flow-canvas" tabindex="0" :aria-label="$label(&quot;流程画布&quot;)" @pointerdown="down($event)" @pointermove="move" @pointerup="up" @pointercancel="up" @lostpointercapture="up" @wheel.prevent="scale(zoom*Math.exp(-$event.deltaY*.001),$event)" @keydown="key" @keyup.space="space=false" @blur="space=false" @dragover.prevent @drop.stop.prevent="drop">
   <div class="flow-world" :style="{transform:`translate(${pan.x}px,${pan.y}px) scale(${zoom})`}">
    <svg class="flow-lines"><defs><marker :id="marker" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8z" fill="currentColor"/></marker></defs><path v-for="edge in edges" :key="edge.id" class="flow-edge" :d="edge.path" :marker-end="`url(#${marker})`"/></svg>
    <button v-for="item in items" :key="item.id" :class="[item.index<0?'flow-endpoint':'canvas-node',{selected:selected===item.index}]" :data-node="item.id" :aria-label="item.name" :style="{left:item.x+'px',top:item.y+'px',height:(item.height||64)+'px'}" @pointerdown.stop="down($event,item)" @click="select(item)">
     <v-icon :icon="item.kind==='start'?'mdi-play':item.kind==='end'?'mdi-stop':palette.find(type=>type.kind===item.kind)?.icon||'mdi-account-check-outline'"/><strong>{{item.name}}</strong><small v-if="item.index>=0">{{item.index+1}} · {{item.children?item.children.length+' 个内部节点':item.kind==='cc'?$label('抄送'):$label('审批')}}</small>
    </button>
   </div>
  </div>
  <aside class="flow-properties"><strong>{{ $label("节点属性") }}</strong><template v-if="selected>=0"><slot :selected="selected"/></template><p v-else>{{selected===-1?$label('开始节点'):selected===-2?$label('结束节点'):$label('选择节点查看属性')}}{{ $label("。拖动改变布局，连线自动跟随。") }}</p></aside>
 </div>
</template>
<style scoped>
.flow-designer{display:grid;grid-template-columns:150px minmax(180px,1fr) 330px;grid-template-rows:auto minmax(0,1fr);height:100%;min-height:300px;border:1px solid var(--line);background:var(--panel)}
.canvas-tools{grid-column:1/-1;display:flex;align-items:center;gap:2px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding:4px}
.flow-palette,.flow-properties{padding:12px;overflow:auto;min-height:0}.flow-palette{border-right:1px solid var(--line)}.flow-properties{border-left:1px solid var(--line)}.flow-palette button{display:flex;gap:6px;padding:10px 4px;margin-top:12px;background:var(--panel-soft);width:100%;cursor:grab}.flow-palette p,.flow-properties>p{font-size:12px;line-height:1.7;color:var(--muted);margin-top:12px}
.flow-canvas{position:relative;overflow:hidden;touch-action:none;background:radial-gradient(var(--line) 1px,transparent 1px) 0 0/16px 16px;cursor:grab;outline-offset:-2px}
.flow-world{position:absolute;inset:0;transform-origin:0 0;pointer-events:none}.flow-lines{position:absolute;width:1px;height:1px;overflow:visible;color:var(--primary);pointer-events:none}.flow-edge{fill:none;stroke:currentColor;stroke-width:2}
.canvas-node,.flow-endpoint{pointer-events:auto;position:absolute;width:180px;height:64px;display:grid;grid-template-columns:24px 1fr;align-content:center;gap:4px;text-align:left;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 12px;box-shadow:0 3px 10px #00000008;cursor:grab;user-select:none}.canvas-node strong{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.canvas-node small{grid-column:2;color:var(--muted)}.selected{border-color:var(--primary);box-shadow:0 0 0 2px var(--sidebar-active)}.flow-palette{user-select:none}.order-actions{display:flex;gap:8px;margin-block:12px}
@media(max-width:1000px){.flow-designer{grid-template-columns:90px minmax(160px,1fr) 240px}.flow-palette{padding:6px}.canvas-tools .v-btn{padding-inline:6px}}
</style>
