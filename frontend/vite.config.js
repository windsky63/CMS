import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import vuetify, { transformAssetUrls } from 'vite-plugin-vuetify'
import { readFileSync, readdirSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const componentMap = Object.assign({}, ...['importMap.json','importMap-labs.json'].map(name => JSON.parse(readFileSync(require.resolve(`vuetify/dist/json/${name}`),'utf8')).components))
const sourceRoot = new URL('./src/',import.meta.url)
const usedComponents = new Set()
for (const file of readdirSync(sourceRoot,{recursive:true}).filter(file => file.endsWith('.vue'))) {
  const source = readFileSync(join(fileURLToPath(sourceRoot),file),'utf8')
  for (const [name] of source.matchAll(/\bV[A-Z][A-Za-z]+\b|\bv-[a-z]+(?:-[a-z]+)*/g)) {
    const component = name.startsWith('v-') ? name.split('-').map(part=>part[0].toUpperCase()+part.slice(1)).join('') : name
    if(componentMap[component]) usedComponents.add(`vuetify/${componentMap[component].from}`)
  }
}

function readPositiveInteger(value, fallback) {
  const parsed = Number.parseInt(value, 10)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback
}

export default defineConfig(({ mode }) => {
  // Vite 自动加载 .env 文件；这里只读取 VITE_ 前缀，避免意外暴露服务端密钥。
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const proxyTimeout = readPositiveInteger(env.VITE_PROXY_TIMEOUT_MS, 20 * 60 * 1000)

  return {
    plugins: [vue({template:{transformAssetUrls}}),vuetify({autoImport:{labs:true,ignore:['VTooltip','Tooltip']}})],
    // Lazy pages introduce Vuetify imports after the initial crawl. Prebundle
    // these exports up front so opening a tutorial cannot trigger a Vite reload.
    optimizeDeps: { include: [...usedComponents, 'vuetify/directives', 'driver.js', 'exceljs', 'jszip'] },
    server: {
      // 默认允许局域网开发访问，部署差异通过环境变量覆盖。
      host: env.VITE_DEV_HOST || '0.0.0.0',
      port: readPositiveInteger(env.VITE_DEV_PORT, 5174),
      proxy: {
        '/api': {
          target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8001',
          changeOrigin: true,
          timeout: proxyTimeout,
          proxyTimeout,
        },
      },
      fs: {
        strict: true,
      },
    },
  }
})
