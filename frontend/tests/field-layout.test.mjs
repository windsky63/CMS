import test from 'node:test'
import assert from 'node:assert/strict'
import { fieldRows, fieldStyle, placeField, swapRowFields } from '../src/platform/forms/fieldLayout.js'
const field = (key, span) => ({ key, label: key, ...(span ? { layout: { span } } : {}) })

test('swapping a pair preserves layout slots, metadata and other rows',()=>{
 const fields=[{...field('a',4),layout:{span:4,start_row:true},required:true},field('b',6),field('c',12)],before=JSON.stringify(fields)
 const next=swapRowFields(fields,'a','b')
 assert.deepEqual(next.map(item=>item.key),['b','a','c'])
 assert.equal(next[0].layout.start_row,true)
 assert.deepEqual(next.map(item=>item.layout.span),[4,6,12])
 assert.equal(next[1].required,true)
 assert.equal(JSON.stringify(fields),before)
 assert.equal(swapRowFields(fields,'b','c'),fields)
})

test('unconfigured fields retain two columns and explicit widths remain unchanged', () => {
 const fields = [field('a'),field('b'),field('c'),field('d')]
 assert.deepEqual(fieldRows(fields).map(row=>row.map(item=>item.key)),[['a','b'],['c','d']])
 assert.equal(fieldStyle(fields[0])['--field-span'],6)
 assert.equal(fieldStyle(field('full',12))['--field-span'],12)
})
test('inline insertion pairs fields and hovering leaves the original draft untouched', () => {
 const fields=[field('a',12),field('b',12),field('c',12)],before=JSON.stringify(fields)
 const next=placeField(fields,fields[1],'a','after')
 assert.deepEqual(fieldRows(next).map(row=>row.map(item=>item.key)),[['a','b'],['c']])
 assert.deepEqual(next.map(item=>item.layout.span),[6,6,12])
 assert.equal(JSON.stringify(fields),before)
})
test('inline drop after a second column stays in that row; row drop creates a separate row', () => {
 const fields=['a','b','c','d'].map(key=>field(key))
 const inline=placeField(fields,fields[2],'b','after')
 assert.deepEqual(fieldRows(inline).map(row=>row.map(item=>item.key)),[['a','b','c'],['d']])
 assert.deepEqual(inline.map(item=>item.layout.span),[4,4,4,12])
 const vertical=placeField(fields,fields[2],'a','below')
 assert.deepEqual(fieldRows(vertical).map(row=>row.map(item=>item.key)),[['a','b'],['c'],['d']])
 assert.deepEqual(vertical.map(item=>item.key).sort(),['a','b','c','d'])
})
test('palette insertion, cancellation and full rows do not lose fields', () => {
 const fields=['a','b','c','d'].map(key=>field(key,3))
 assert.equal(placeField(fields,field('new'),'a','after'),null)
 assert.equal(placeField(fields,fields[0],'a','after'),null)
 const next=placeField(fields,field('new'),'d','below')
 assert.equal(next.length,5)
 assert.equal(next.at(-1).layout.span,12)
 assert.equal(fields.length,4)
})
