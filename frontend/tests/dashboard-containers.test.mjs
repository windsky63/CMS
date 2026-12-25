import test from 'node:test'
import assert from 'node:assert/strict'
import {flattenWidgets,placeInSlot,detachWidget,removeWidget,resizeLayout} from '../src/plugins/dashboard/containers.js'
const layout=()=>({id:'layout',kind:'layout',columns:2,children:[null,null],width:12})

test('组件从画布移入容器空列，保留原始输入',()=>{
 const items=[layout(),{id:'metric',kind:'metric',width:6}]
 const moved=placeInSlot(items,items[1],'layout',0)
 assert.equal(moved.length,1)
 assert.equal(moved[0].children[0].id,'metric')
 assert.equal(moved[0].children[0].width,12)
 assert.equal(items[0].children[0],null)
 assert.equal(flattenWidgets(moved).length,2)
})
test('已有组件在两列之间交换，新增组件不能覆盖已有内容',()=>{
 const a={id:'a',kind:'text'},b={id:'b',kind:'metric'}
 const items=[{...layout(),children:[a,b]}]
 assert.deepEqual(placeInSlot(items,a,'layout',1)[0].children.map(x=>x.id),['b','a'])
 assert.equal(placeInSlot(items,{id:'new',kind:'text'},'layout',1),null)
 assert.equal(placeInSlot(items,layout(),'layout',0),null)
})
test('减少列数和移除容器都把其中组件移回画布',()=>{
 const a={id:'a',kind:'text'},b={id:'b',kind:'metric'}
 const items=[{...layout(),children:[a,b]}]
 const resized=resizeLayout(items,'layout',1)
 assert.equal(resized[0].columns,1)
 assert.deepEqual(resized[0].children,[a])
 assert.equal(resized[1].id,'b')
 assert.deepEqual(removeWidget(items,'layout').map(x=>x.id),['a','b'])
 assert.equal(detachWidget(items,'a')[0].children[0],null)
 assert.equal(removeWidget(items,'a')[0].children[0],null)
})

test('根组件与列内容交换时保持原根位置的宽度和换行规则',()=>{
 const outside={id:'outside',kind:'text',width:6}
 const inside={id:'inside',kind:'text',width:12,start_row:true}
 const swapped=placeInSlot([outside,{...layout(),children:[inside,null]}],outside,'layout',0)
 assert.equal(swapped[0].id,'inside')
 assert.equal(swapped[0].width,6)
 assert.equal(Object.hasOwn(swapped[0],'start_row'),false)
})
