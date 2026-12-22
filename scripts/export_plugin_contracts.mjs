import { readdir, mkdir, writeFile } from 'node:fs/promises'
import { resolve, dirname } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const folder = resolve(root, 'frontend/src/plugins')
const plugins = []
for (const entry of await readdir(folder, { withFileTypes: true })) {
  if (!entry.isDirectory()) continue
  const { default: plugin } = await import(pathToFileURL(resolve(folder, entry.name, 'manifest.js')))
  if (plugin.id !== entry.name) throw Error(`Plugin directory must match id: ${entry.name}`)
  if (!plugin.id || plugin.apiVersion !== 1 || !/^\d+\.\d+\.\d+$/.test(plugin.version)) throw Error(`Invalid plugin contract: ${entry.name}`)
  plugins.push({ id: plugin.id, version: plugin.version, apiVersion: plugin.apiVersion,
    requires: plugin.requires || [], fieldControls: (plugin.fieldControls || []).map(c=>({id:c.id,baseType:c.baseType})) })
}
if (new Set(plugins.map(p=>p.id)).size !== plugins.length) throw Error('Duplicate plugin IDs')
const target = resolve(root, 'frontend/public/plugin-contracts.json')
await mkdir(dirname(target), { recursive: true })
await writeFile(target, JSON.stringify({ apiVersion: 1, plugins: plugins.sort((a,b)=>a.id.localeCompare(b.id)) }, null, 2))
console.log(`Exported ${plugins.length} plugin contracts`)
