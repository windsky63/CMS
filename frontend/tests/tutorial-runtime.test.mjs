import test from 'node:test'
import assert from 'node:assert/strict'
import {createTutorialRuntime} from '../src/plugins/tutorials/runtime.js'
import {installRequestTransport,previewRequest,registerPreviewState,discardPreviewChanges,isDiscardingPreview} from '../src/platform/requestTransport.js'
import {savePreviewReturnPath,readPreviewReturnPath,consumePreviewReturnPath,clearPreviewReturnPath} from '../src/platform/previewNavigation.js'
const example={project:{id:7,name:'教程示例应用'},table:{id:8,name:'台账',revision:1,fields:[{key:'code',label:'编号',required:true,unique:true,type:'text'}]},rows:[{code:'EXAMPLE-001'}]}

test('queued preview requests cannot run inside a replacement preview',async()=>{
 let calls=0
 const remove=installRequestTransport(()=>({old:true}))
 const request=previewRequest('/example/').response
 remove()
 const replacement=installRequestTransport(()=>{calls++;return {new:true}})
 try { await assert.rejects(request,error=>error.name==='AbortError');assert.equal(calls,0) }
 finally { replacement() }
})

test('responses from a disposed preview are discarded',async()=>{
 let finish
 const remove=installRequestTransport(()=>new Promise(resolve=>finish=resolve))
 const request=previewRequest('/example/').response
 await Promise.resolve()
 remove();finish({old:true})
 await assert.rejects(request,error=>error.name==='AbortError')
})

test('message center stays empty and read-only inside a tutorial',async()=>{
 const runtime=createTutorialRuntime(example,'platform.record')
 assert.deepEqual((await runtime.request('/platform/notifications/inbox/')).rows,[])
 await assert.rejects(runtime.request('/platform/notifications/inbox/',{method:'PATCH',body:{ids:[1],read:true}}),/尚不支持/)
})
test('practice edits live only in memory and reset on a new tutorial',async()=>{
 const runtime=createTutorialRuntime(example,'platform.record')
 await assert.rejects(runtime.request('/business-tables/8/rows/',{method:'POST',body:{values:{code:'EXAMPLE-001'}}}),/不能重复/)
 await assert.rejects(runtime.request('/business-tables/8/rows/',{method:'POST',body:{values:{}}}),/请填写编号/)
 await runtime.request('/business-tables/8/rows/',{method:'POST',body:{values:{code:'NEW'}}})
 assert.equal((await runtime.request('/business-tables/8/rows/')).rows.length,2)
 assert.equal((await createTutorialRuntime(example,'platform.record').request('/business-tables/8/rows/')).rows.length,1)
 assert.equal(example.rows.length,1)
 await assert.rejects(runtime.request('/accounts/register/',{method:'POST',body:{}}),/尚不支持/)
})
test('temporary platform and PipeCloud APIs stay within the fixed example',async()=>{
 const runtime=createTutorialRuntime(example,'pipecloud.initial')
 assert.equal((await runtime.request('/pipecloud/business/summary/')).hasInitializationData,false)
 await runtime.request('/pipecloud/business/file-parser/confirm/',{method:'POST'})
 assert.equal((await runtime.request('/pipecloud/business/summary/')).hasInitializationData,true)
 const summary=await runtime.request('/pipecloud/business/summary/')
 assert.ok(summary.modules.some(item=>item.key==='initialization'&&item.actions.some(action=>action.key==='prefab-weld-library')))
 const catalog=await runtime.request('/projects/')
 assert.deepEqual(catalog.rows.map(item=>item.id),[7])
})
test('preview cleanup restores existing and lazily registered preferences',async()=>{
 const existing={value:{enabled:true}},lazy={value:['original']}
 registerPreviewState([existing])
 const remove=installRequestTransport(async()=>({demo:true}))
 registerPreviewState([lazy]);existing.value.enabled=false;lazy.value.push('temporary')
 assert.deepEqual(await previewRequest('/example/').response,{demo:true})
 assert.throws(()=>installRequestTransport(()=>({})),/已有预览/)
 remove();remove()
 assert.deepEqual(existing.value,{enabled:true});assert.deepEqual(lazy.value,['original']);assert.equal(previewRequest('/example/'),null)
 await assert.rejects(discardPreviewChanges(async()=>{assert.equal(isDiscardingPreview(),true);throw new Error('test')}),/test/)
 assert.equal(isDiscardingPreview(),false)
})

test('preview reload recovery preserves the complete local URL and consumes it once',()=>{
 const values=new Map(),storage={setItem:(key,value)=>values.set(key,value),getItem:key=>values.get(key),removeItem:key=>values.delete(key)}
 savePreviewReturnPath('/origin?view=records#details',storage)
 assert.equal(readPreviewReturnPath(storage),'/origin?view=records#details')
 assert.equal(consumePreviewReturnPath(storage),'/origin?view=records#details')
 assert.equal(consumePreviewReturnPath(storage),null)
 for(const path of ['https://example.com','//example.com','/\\example.com','/home\n'])assert.throws(()=>savePreviewReturnPath(path,storage))
 savePreviewReturnPath('/origin',storage);clearPreviewReturnPath(storage);assert.equal(consumePreviewReturnPath(storage),null)
})
