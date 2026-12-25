import { coloredMenuIcons } from './menuIcons.js'
export { coloredMenuIcons, selectableMenuIcons, canonicalMenuIcon } from './menuIcons.js'

// All semantic icon definitions live here. Consumers use keys, not library-specific names.
export const platformIcons = {
  ...Object.fromEntries(Object.entries(coloredMenuIcons).map(([key,svg])=>[`menu/${key}`,{svg}])),
  folder:{mdi:'mdi-folder',color:'#d9a23c'},
  file:{mdi:'mdi-file-outline',color:'#7a8799'},
  pdf:{mdi:'mdi-file-pdf-box',color:'#dc5454'},
  document:{mdi:'mdi-file-word-box',color:'#477dc0'},
  spreadsheet:{mdi:'mdi-file-excel-box',color:'#3e986e'},
  presentation:{mdi:'mdi-file-powerpoint-box',color:'#d58050'},
  image:{mdi:'mdi-file-image',color:'#a16bb8'},
  archive:{mdi:'mdi-folder-zip-outline',color:'#b99a4f'},
  text:{mdi:'mdi-file-document-outline',color:'#7194b4'},
  code:{mdi:'mdi-file-code-outline',color:'#6485bd'},
  drawing:{mdi:'mdi-file-cad',color:'#498e9c'},
  model:{mdi:'mdi-cube-outline',color:'#6789ba'},
  audio:{mdi:'mdi-file-music-outline',color:'#b772a1'},
  video:{mdi:'mdi-file-video-outline',color:'#8979b7'},
}
export const fileIconGroups = {
  pdf:['pdf'],document:['doc','docx','odt','rtf'],spreadsheet:['xls','xlsx','csv','ods'],
  presentation:['ppt','pptx','odp'],image:['png','jpg','jpeg','gif','webp','svg','bmp','tif','tiff','ico'],
  archive:['zip','rar','7z','tar','gz','bz2','xz'],text:['txt','log','md'],
  code:['json','xml','yaml','yml','js','ts','py','html','css','sql'],
  drawing:['pcf','idf','dwg','dxf'],model:['ifc','obj','stl','gltf','glb','step','stp'],
  audio:['mp3','wav','ogg','flac','m4a'],video:['mp4','webm','mov','avi','mkv'],
}
const extensionIcons = new Map(Object.entries(fileIconGroups).flatMap(([key,extensions])=>extensions.map(extension=>[extension,key])))
export function fileExtension(name) {
  const value=String(name||'').split(/[\\/]/).at(-1),index=value.lastIndexOf('.')
  return index>0&&index<value.length-1?value.slice(index+1).toLowerCase():''
}
export const fileIconKey = name => extensionIcons.get(fileExtension(name))||'file'
export const iconDefinition = name => platformIcons[name]||platformIcons.file
