import test from 'node:test'
import assert from 'node:assert/strict'
import { selectionRect, rectangleSelection } from '../src/platform/files/dragSelection.js'
const entries=[{key:'file:1',left:10,top:10,right:50,bottom:50},{key:'folder:2',left:70,top:10,right:110,bottom:50},{key:'file:3',left:10,top:80,right:50,bottom:120}]
test('box selection works in either drag direction and selects overlapping files and folders',()=>{
 const rect=selectionRect({x:120,y:60},{x:0,y:0})
 assert.deepEqual(rect,{left:0,top:0,right:120,bottom:60})
 assert.deepEqual(rectangleSelection(rect,entries),['file:1','folder:2'])
 assert.deepEqual(rectangleSelection({left:50,top:0,right:60,bottom:60},entries),[])
 assert.deepEqual(rectangleSelection({left:20,top:20,right:20,bottom:20},entries),[])
})
test('modifier selection is always derived from the initial selection without mutation',()=>{
 const initial=['file:1','file:3'],before=JSON.stringify(entries),rect={left:0,top:0,right:120,bottom:60}
 assert.deepEqual(rectangleSelection(rect,entries,initial,'add'),['file:1','file:3','folder:2'])
 assert.deepEqual(rectangleSelection(rect,entries,initial,'toggle'),['file:3','folder:2'])
 assert.deepEqual(initial,['file:1','file:3'])
 assert.equal(JSON.stringify(entries),before)
})
