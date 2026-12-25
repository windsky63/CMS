import test from 'node:test'
import assert from 'node:assert/strict'
import { createSessionCache } from '../src/services/sessionCache.js'
import { transferFile } from '../src/platform/files/resumableTransfer.js'

test('session checks merge, expire and preserve login state during network errors',async()=>{
 let calls=0,time=0,fail=false,latest
 const cache=createSessionCache(async()=>{calls++;if(fail)throw Error('offline');return true},value=>latest=value,{now:()=>time,ttl:10})
 await Promise.all([cache.refresh(),cache.refresh(),cache.refresh()]);assert.equal(calls,1)
 await cache.refresh();assert.equal(calls,1)
 time=11;fail=true;await assert.rejects(cache.refresh());assert.equal(latest,true)
 fail=false;await cache.refresh();assert.equal(calls,3)
})
test('late session responses cannot undo logout',async()=>{
 let resolve,latest
 const cache=createSessionCache(()=>new Promise(done=>resolve=done),value=>latest=value)
 const request=cache.refresh();await Promise.resolve();cache.set(false);resolve(true);await request;assert.equal(latest,false)
})
test('upload resumes and recovers a committed chunk whose response was lost',async()=>{
 const file=Object.assign(new Blob(['abcdefghij']),{name:'resume.txt'});let offset=4,sent=0
 const state=()=>({id:'session',offset,chunk_size:3})
 const result=await transferFile(file,{fingerprint:'f',begin:async()=>state(),status:async()=>state(),send:async(id,start,chunk)=>{assert.equal(start,offset);offset+=chunk.size;sent++;if(sent===1)throw Error('lost response');return state()},finish:async()=>({ok:offset===10})})
 assert.equal(result.ok,true);assert.equal(sent,2)
})
test('paused uploads do not start another request',async()=>{
 const controller=new AbortController();controller.abort()
 await assert.rejects(transferFile(new Blob(['x']),{signal:controller.signal,begin:()=>{throw Error('must not start')}}),error=>error.name==='AbortError')
})
test('a lost completion response uses the committed result without uploading twice',async()=>{
 const file=Object.assign(new Blob(['abc']),{name:'done.txt'})
 const result=await transferFile(file,{fingerprint:'f',begin:async()=>({id:'session',offset:3}),finish:async()=>{throw Error('lost completion')},status:async()=>({status:'completed',result:{id:42}})})
 assert.deepEqual(result,{file:{id:42}})
})
