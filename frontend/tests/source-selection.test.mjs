import { test } from 'node:test'
import assert from 'node:assert/strict'
import { coveringFolder, folderKey, ruleContains, selectionPayload } from '../src/platform/files/sourceSelection.js'
const root={folder_id:1,table_id:null,revision:2,unit:'U',path:[1]}
const child={folder_id:2,table_id:null,revision:1,path:[1,2]}
const grand={folder_id:3,table_id:null,revision:1,path:[1,2,3]}
test('folder rules include descendants and keep table scope',()=>{
 assert.equal(ruleContains(root,null,[1,2]),true)
 assert.equal(ruleContains(root,5,[1,2]),false)
 assert.equal(ruleContains({folder_id:null,table_id:5},5,[]),true)
 assert.notEqual(folderKey(null,1),folderKey(5,1))
})
test('more specific selection can restore a subtree under an excluded directory',()=>{
 const roots=new Map([[1,root],[3,grand]]),excluded=new Map([[2,child]])
 assert.equal(coveringFolder(roots,excluded,null,[1,2]),null)
 assert.equal(coveringFolder(roots,excluded,null,[1,2,3]).folder_id,3)
 assert.equal(coveringFolder(roots,excluded,null,[1]).folder_id,1)
})
test('wire payload stores compact rules and overrides without enumerating descendants',()=>{
 const payload=selectionPayload(new Map([[1,root]]),new Map([[2,child]]),new Map([[45,{}]]),new Map([[50,{id:50,revision:4,unit:'A',name:'hidden'}]]))
 assert.deepEqual(payload,{folders:[{folder_id:1,table_id:null,revision:2,unit:'U'}],excluded_folders:[{folder_id:2,table_id:null,revision:1}],excluded_files:[45],units:[{id:50,revision:4,unit:'A'}]})
})
