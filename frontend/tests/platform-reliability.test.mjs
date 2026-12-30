import test from 'node:test'
import assert from 'node:assert/strict'
import { createSessionCache } from '../src/services/sessionCache.js'
import { uuid } from '../src/platform/uuid.js'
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

test('UUIDs use the native API when available and preserve v4 bits on HTTP', () => {
 const native={randomUUID(){assert.equal(this,native);return 'native'}}
 assert.equal(uuid(native),'native')
 const source={getRandomValues(bytes){return bytes.fill(255)}}
 assert.equal(uuid(source),'ffffffff-ffff-4fff-bfff-ffffffffffff')
 source.getRandomValues=bytes=>bytes.fill(0)
 assert.equal(uuid(source),'00000000-0000-4000-8000-000000000000')
})

import { ref } from 'vue'
import { useAsyncResource } from '../src/platform/useAsyncResource.js'
import { editGroup } from '../src/platform/designHistory.js'
import { frameText } from '../src/plugins/assistant/frameText.js'
import { useWorkspaceRefresh } from '../src/plugins/pipecloud/business/views/PrefabWorkspace/useWorkspaceRefresh.js'
import { useScheduleCalendar, weekendDatesBetween } from '../src/plugins/pipecloud/business/views/PrefabWorkspace/useScheduleCalendar.js'

test('obsolete reads cannot publish data, errors or loading state; retry repeats only latest read',async()=>{
 const resource=useAsyncResource()
 const data=[]
 let finish, reject, old, calls=0
 const first=resource.run(signal=>{old=signal;return new Promise(done=>{finish=done})},v=>data.push(v))
 const second=resource.run(()=>++calls===1?new Promise((_,fail)=>{reject=fail}):'new',v=>data.push(v))
 assert.equal(old.aborted,true)
 finish('old')
 await first
 assert.equal(resource.loading.value,true)
 assert.deepEqual(data,[])
 reject(Error('unavailable'))
 await second
 assert.equal(resource.error.value,'unavailable')
 await resource.retry()
 assert.equal(resource.error.value,'')
 assert.deepEqual(data,['new'])
 const controller=new AbortController()
 const third=resource.run(()=>Promise.reject(Error('ignored')),v=>data.push(v),{signal:controller.signal})
 controller.abort()
 await third
 assert.equal(resource.loading.value,false)
 assert.equal(resource.error.value,'')
 assert.deepEqual(data,['new'])
})

test('workspace awaits summary once, starts independent reads together, cancels stale loads',async()=>{
 const events=[],pending=[]
 const reader=name=>({signal})=>new Promise(done=>{events.push(name);pending.push({signal,done})})
 const workspace=useWorkspaceRefresh(()=>events.push('route'),[reader('a'),reader('b')],reader('summary'))
 const first=workspace.refreshWorkspace()
 assert.deepEqual(events,['summary'])
 const second=workspace.runWorkspaceLoad()
 assert.deepEqual(events,['summary','route','a','b'])
 assert.equal(pending[0].signal.aborted,true)
 pending[0].done()
 await first
 assert.equal(events.length,4)
 workspace.cancelWorkspaceLoad()
 for(const item of pending.slice(1)){assert.equal(item.signal.aborted,true);item.done()}
 await second
})

test('PipeCloud calendars share date rules but preserve per-plan data and welding date semantics',()=>{
 const weekends=ref(weekendDatesBetween('2026-01-01','2026-01-05'))
 assert.deepEqual(weekends.value,['2026-01-03','2026-01-04'])
 const weld=ref({skipHolidays:true}),cut=ref({skipHolidays:true})
 const a=useScheduleCalendar(weld,weekends,{welding:true}),b=useScheduleCalendar(cut,weekends)
 a.updateHolidays(['2026-01-02','2026-01-04','2026-01-02'])
 assert.deepEqual(a.calendar.value,['2026-01-02','2026-01-04'])
 assert.deepEqual(b.calendar.value,weekends.value)
 a.updateStart('20260107')
 b.updateStart('20260108')
 assert.equal(weld.value.weldDate,'2026-01-07')
 assert.equal(cut.value.weldStartDate,'2026-01-08')
 assert.equal(cut.value.weldDate,undefined)
 weld.value.skipHolidays=false
 a.sync()
 assert.equal(weld.value.canceledWeekendDates,'')
 assert.deepEqual(a.calendar.value,[])
})

test('undo groups typing only within the same control and ends on reset or non-text changes',()=>{
 const group=editGroup(),a={},b={}
 assert.equal(group.begin(a,10),true)
 assert.equal(group.begin(a,200),false)
 assert.equal(group.begin(b,250),true)
 assert.equal(group.begin(b,1000),true)
 group.reset()
 assert.equal(group.begin(b,1100),true)
 assert.equal(group.begin(null,1150),true)
 assert.equal(group.begin(null,1151),true)
})

test('assistant batches stream updates per frame and discards reset text',t=>{
 let scheduled=0,callback
 const output=[]
 const previous=[globalThis.requestAnimationFrame,globalThis.cancelAnimationFrame]
 t.after(()=>{[globalThis.requestAnimationFrame,globalThis.cancelAnimationFrame]=previous})
 globalThis.requestAnimationFrame=fn=>{callback=fn;return ++scheduled}
 globalThis.cancelAnimationFrame=()=>{callback=null}
 const stream=frameText(text=>output.push(text))
 for(let i=0;i<100;i++)stream.append('a')
 assert.equal(scheduled,1)
 callback()
 stream.append('ignored')
 stream.clear()
 stream.append('done')
 stream.flush()
 assert.deepEqual(output,['a'.repeat(100),'done'])
 assert.equal(callback,null)
})
