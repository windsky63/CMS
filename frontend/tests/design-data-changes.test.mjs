import test from 'node:test'
import assert from 'node:assert/strict'
import { designDataChanges } from '../src/platform/forms/designDataChanges.js'

const original = { fields:[{key:'code',type:'text',label:'编号'}] }
const schema = { revision:7, name:'新名称', fields:[...original.fields,{key:'flag',type:'boolean'},{key:'count',type:'integer'}] }
test('design backfill retains false and zero and includes the complete design', () => {
  const changes = designDataChanges(schema, original, {flag:{mode:'default',value:false},count:{mode:'default',value:0}})
  assert.deepEqual(changes.defaults,{flag:false,count:0})
  assert.deepEqual(changes.definition,{name:schema.name,fields:schema.fields})
  assert.equal(changes.revision,7)
})
test('ordinary saves ignore removed fields and preserve original fields', () => {
  assert.equal(designDataChanges(schema,original,{code:{mode:'default',value:'overwrite'},removed:{mode:'default',value:'old'}}),null)
})
test('conversion requires an original source and an eligible new target', () => {
  assert.deepEqual(designDataChanges(schema,original,{count:{mode:'copy',source:'code'}}).copy_from,{count:'code'})
  assert.throws(() => designDataChanges(schema,original,{count:{mode:'copy',source:'flag'}}))
  assert.throws(() => designDataChanges({...schema,fields:[{key:'count',type:'integer',unique:true}]},original,{count:{mode:'default',value:1}}))
  assert.throws(() => designDataChanges(schema,original,{count:{mode:'default',value:''}}))
})
