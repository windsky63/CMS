import { effectScope } from 'vue'
import test from 'node:test'
import assert from 'node:assert/strict'
import { activeConfirmation, finishConfirmation, useConfirmation } from '../src/platform/confirmation.js'
test('unsaved confirmation is asynchronous, deduplicates pending prompts and preserves cancellation', async () => {
 const scope=effectScope(),confirm=scope.run(useConfirmation)
 const first=confirm();assert.equal(confirm(),first);assert.match(activeConfirmation.value.title,/退出编辑/)
 finishConfirmation(false);assert.equal(await first,false)
 const second=confirm();finishConfirmation(true);assert.equal(await second,true);scope.stop()
})
test('disposing an owner resolves its prompt and advances the queue without approving edits',async()=>{
 const first=effectScope(),second=effectScope(),a=first.run(useConfirmation),b=second.run(useConfirmation)
 const pendingA=a(),pendingB=b({title:'queued'})
 first.stop();assert.equal(await pendingA,false);assert.equal(activeConfirmation.value.title,'queued')
 second.stop();assert.equal(await pendingB,false);assert.equal(activeConfirmation.value,null)
})
