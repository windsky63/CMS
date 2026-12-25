import test from 'node:test'
import assert from 'node:assert/strict'
import { fileIconKey, fileExtension, platformIcons, coloredMenuIcons } from '../src/platform/icons/catalog.js'
test('file icons use case insensitive extensions and safe fallbacks',()=>{
 for(const [name,key] of [['图纸.PCF','drawing'],['unit.idf','drawing'],['report.PDF','pdf'],['data.xlsx','spreadsheet'],['photo.jpg','image'],['archive.tar.gz','archive'],['unknown.xyz','file'],['README','file'],['.gitignore','file']])assert.equal(fileIconKey(name),key)
 assert.equal(fileExtension('a/b/图纸.DWG'),'dwg')
 assert.equal(fileExtension('name.'),'')
 for(const svg of Object.values(coloredMenuIcons))assert.ok(Object.values(platformIcons).some(icon=>icon.svg===svg))
})
