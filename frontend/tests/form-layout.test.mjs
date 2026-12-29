import test from 'node:test'
import assert from 'node:assert/strict'
import { cleanLayout, completeLayout, placeLayoutField, assignLayoutFields, placeLayoutControl } from '../src/platform/forms/formLayout.js'
const fields=['a','b','c'].map(key=>({key}))
test('missing layout fields remain visible; removed fields are cleaned without mutation',()=>{
 const layout=[{id:'g',type:'group',fields:['a','gone']},{id:'t',type:'tabs',pages:[{title:'One',fields:['a','b']}]}]
 const before=JSON.stringify(layout),next=completeLayout(layout,fields)
 assert.equal(next[0].fields,undefined);assert.equal(next[1].key,'a');assert.deepEqual(next[2].pages[0].fields,['b'])
 assert.equal(next[3].key,'c');assert.equal(JSON.stringify(layout),before)
 assert.equal(completeLayout([],fields).length,3)
})
test('moving between containers removes the old reference and preserves other fields',()=>{
 const layout=[{id:'g',type:'group',fields:['a']},{id:'t',type:'tabs',pages:[{title:'One',fields:['b','c']}]}]
 const next=placeLayoutField(layout,fields,'a','b','after')
 assert.equal(next[0].fields,undefined);assert.deepEqual(next[1].pages[0].fields,['b','a','c'])
 assert.deepEqual(layout[0].fields,['a'])
 assert.deepEqual(cleanLayout(next,fields),next)
})

test('canvas assignment moves fields between groups and tabs without the properties sidebar',()=>{
 const layout=[{id:'g',type:'columns',columns:2,fields:['a','b']},{id:'t',type:'tabs',pages:[{title:'One',fields:['c']}]}]
 const before=JSON.stringify(layout),next=assignLayoutFields(layout,fields,'t',['b','c'],0)
 assert.deepEqual(next[0].fields,['a']);assert.deepEqual(next[1].pages[0].fields,['b','c'])
 assert.equal(JSON.stringify(layout),before)
 assert.deepEqual(assignLayoutFields(next,fields,'missing',['a']),next)
 assert.deepEqual(assignLayoutFields(next,fields,'t',['a'],9),next)
})

test('group headings are draggable separators and never contain fields',()=>{
 const layout=[{id:'heading',type:'group',title:'Details'},...fields.map(field=>({id:`field:${field.key}`,type:'field',key:field.key}))]
 const moved=placeLayoutControl(layout,fields,{id:'heading',target:'field:b',position:'after'})
 assert.deepEqual(moved.map(node=>node.id),['field:a','field:b','heading','field:c'])
 assert.equal(moved[2].fields,undefined)
 assert.deepEqual(assignLayoutFields(moved,fields,'heading',['a']),moved)
 const added=placeLayoutControl(moved,fields,{type:'description',target:'field:a',position:'before'})
 assert.equal(added[0].type,'description')
 assert.deepEqual(layout.map(node=>node.id),['heading','field:a','field:b','field:c'])
})

import {visibleFields} from '../src/platform/forms/conditions.js'
test('条件显示和必填保留长整数精度并正确区分否与空值',()=>{
 const fields=[{key:'size',type:'integer'},{key:'approved',type:'boolean'},
  {key:'reason',visible_if:{field:'approved',op:'eq',value:false},required_if:{field:'size',op:'gt',value:'9007199254740992'}}]
 assert.equal(visibleFields(fields,{}).length,2)
 assert.equal(visibleFields(fields,{approved:false,size:'9007199254740993'})[2].required,true)
 assert.equal(visibleFields(fields,{approved:false,size:'9007199254740992'})[2].required,false)
})

import {parseCells,decimalTotal} from '../src/platform/forms/pasteRows.js'
test('粘贴明细校验容量、列数和是非，精确合计金额',()=>{
 const fields=[{type:'money',key:'cost'},{type:'boolean',key:'ok'}]
 const rows=parseCells('0.12\t是\r\n0.19\t否\n',fields,2)
 assert.equal(rows[1].ok,false)
 assert.equal(decimalTotal(rows.map(values=>({values})),'cost'),'0.31')
 assert.throws(()=>parseCells('A\t否\tB',fields,2))
 assert.throws(()=>parseCells('A\t未知',fields,2))
 assert.throws(()=>parseCells('A\nB',fields,1))
})
