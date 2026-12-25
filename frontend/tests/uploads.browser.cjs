const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE })
  try {
    const page = await browser.newPage({ viewport: { width: 1200, height: 1000 } }), errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.route('**/uploads-probe', route => route.fulfill({ contentType: 'text/html', body: `<div id="app"></div><script type="module">
      import { createApp } from '/node_modules/.vite/deps/vue.js';
      import '/src/style.css'; import '/src/styles/dialogs.css'; import '/src/plugins/pipecloud/business/business.css';
      import { vuetify } from '/src/plugins/vuetify.js'; import { i18n, translateUi } from '/src/i18n.js';
      import Probe from '/tests/fixtures/UploadsProbe.vue';
      const app = createApp(Probe); app.config.globalProperties.$label = translateUi; app.use(i18n).use(vuetify).mount('#app');
    </script>` }))
    await page.goto(`${process.env.ERP_BROWSER_URL || 'http://127.0.0.1:5174'}/uploads-probe`)
    const single = page.locator('[data-probe="single"]'), designs = page.locator('[data-probe="design"]'), legacy = page.locator('[data-probe="legacy"]')
    await single.locator('.upload-dropzone').waitFor()
    const file = name => ({ name, mimeType: 'application/octet-stream', buffer: Buffer.from('code\nA1') })
    for (const theme of ['pipecloud', 'pipecloudGray', 'pipecloudDark']) {
      await page.evaluate(async theme => {
        const { setTheme, themeAppearance } = await import('/src/services/themeSettings.js')
        setTheme(theme); document.documentElement.dataset.theme = themeAppearance(theme).mode
      }, theme)
      await page.locator(`.v-application.v-theme--${theme}`).waitFor()
      const colors = await page.locator('[data-probe="create"]').evaluate(node => ({ button: getComputedStyle(node).color, text: getComputedStyle(node.querySelector('.v-btn__content')).color, icon: getComputedStyle(node.querySelector('.v-btn__prepend')).color, background: getComputedStyle(node).backgroundColor }))
      assert.equal(colors.text, colors.button, `${theme}: button text inherits theme foreground`)
      assert.equal(colors.icon, colors.button)
      assert.notEqual(colors.text, colors.background)
      const styles = await page.locator('[data-probe] .upload-dropzone').evaluateAll(nodes => nodes.map(node => { const s = getComputedStyle(node); return [s.borderRadius, s.borderStyle, s.padding, s.backgroundColor] }))
      assert.equal(styles.length, 3)
      assert.deepEqual(styles[0], styles[1]); assert.deepEqual(styles[0], styles[2])
    }
    await single.locator('input.upload-native').setInputFiles(file('records.CSV'))
    await single.getByText('records.CSV', { exact: true }).waitFor()
    await single.locator('input.upload-native').setInputFiles(file('invalid.txt'))
    assert.match(await single.getByRole('alert').innerText(), /csv/)
    assert.equal(await single.getByText('records.CSV', { exact: true }).count(), 1)
    await single.locator('input.upload-native').setInputFiles(file('replacement.xlsx'))
    assert.equal(await single.getByText('records.CSV', { exact: true }).count(), 0)
    await page.locator('#disable').click()
    assert.equal(await single.locator('.upload-dropzone').getAttribute('tabindex'), '-1')
    assert.equal(await single.locator('input.upload-native').isDisabled(), true)
    await page.locator('#disable').click()
    await single.getByRole('button', { name: '清空', exact: true }).click()
    assert.equal(await single.locator('.selected-files-row').count(), 0)
    await designs.locator('input.upload-native').setInputFiles([file('A.pcf'), file('B.idf')])
    await designs.locator('.upload-dropzone').evaluate(node => {
      const transfer = new DataTransfer()
      transfer.items.add(new File(['C'], 'C.pcf', { lastModified: 123 }))
      for (let i = 0; i < 2; i++) node.dispatchEvent(new DragEvent('drop', { dataTransfer: transfer, bubbles: true, cancelable: true }))
    })
    assert.equal(await designs.locator('.selected-files-row').count(), 3)
    await legacy.locator('input.upload-native').setInputFiles(file('old.xlsx'))
    await legacy.locator('input.upload-native').setInputFiles(file('new.xlsx'))
    assert.equal(await legacy.locator('.selected-files-row').count(), 1)
    assert.equal(await legacy.getByText('old.xlsx', { exact: true }).count(), 0)
    await page.locator('#open-import').click()
    const dialog = page.getByRole('dialog')
    await dialog.locator('.upload-dropzone').waitFor()
    assert.equal(await dialog.getByRole('button', { name: '读取文件', exact: true }).isDisabled(), true)
    await dialog.locator('input.upload-native').setInputFiles(file('records.csv'))
    assert.equal(await dialog.getByRole('button', { name: '读取文件', exact: true }).isEnabled(), true)
    await page.setViewportSize({ width: 390, height: 844 })
    const box = await dialog.locator('.upload-dropzone').boundingBox()
    assert.ok(box.x >= 0 && box.x + box.width <= 390)
    assert.deepEqual(errors, [])
    console.log('PASS: shared upload styles, file selection, disabled states, import dialog, mobile layout and button theme colors')
  } finally { await browser.close() }
})().catch(error => { console.error(error); process.exitCode = 1 })
