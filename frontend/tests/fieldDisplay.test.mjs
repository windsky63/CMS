import test from 'node:test'
import assert from 'node:assert/strict'
import {displayFieldValue,recordTitle} from '../src/platform/forms/fieldDisplay.js'
import {applicationBackground} from '../src/platform/applicationColors.js'

test('zero and false remain meaningful field values and titles',()=>{
 const fields=[{key:'zero',type:'integer'},{key:'false',type:'boolean'}],row={values:{zero:0,false:false}},table={name:'表单',fields}
 assert.equal(displayFieldValue(fields[0],row),'0')
 assert.equal(displayFieldValue(fields[1],row),'否')
 assert.equal(recordTitle(table,row,'false'),'否')
 assert.equal(recordTitle(table,row,'zero'),'0')
 assert.equal(recordTitle(table,row,''),'表单')
})
test('record details show readable dictionary, member, attachment and JSON values',()=>{
 const row={values:{dictionary:'active',member:7,attachment:[1],json:{a:0}},memberNames:{member:'张三'},attachmentFiles:{attachment:[{id:1,name:'附件.pdf'}]}}
 assert.equal(displayFieldValue({key:'dictionary',type:'dictionary',options:[{value:'active',title:'有效'}]},row),'有效')
 assert.equal(displayFieldValue({key:'member',type:'member'},row),'张三')
 assert.equal(displayFieldValue({key:'attachment',type:'attachment'},row),'附件.pdf')
 assert.equal(displayFieldValue({key:'json',type:'json'},row,true),'{\n  "a": 0\n}')
})
test('automatic application colors are stable and invalid color strings are ignored',()=>{
 assert.equal(applicationBackground({id:3}),applicationBackground({id:3}))
 assert.equal(applicationBackground({id:3,icon_background:'#123ABC'}),'#123ABC')
 assert.notEqual(applicationBackground({id:3,icon_background:'url(test)'}),'url(test)')
 assert.ok(applicationBackground({id:'invalid'}).startsWith('#'))
})
