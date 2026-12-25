<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useDisplay } from 'vuetify'
import { fetchProjectSpools } from '../../api/projects'
import DataVTable from '../../components/DataVTable.vue'
import SpoolCheckHeader from './SpoolCheckHeader.vue'
import SpoolStructureViewer from './SpoolStructureViewer.vue'
import { t } from '../../services/pipecloudState'
import { selectedProjectId } from '../../../../../services/projectState'
import { watchUiMessageSources } from '../../services/uiMessages'
import { useMobilePullToRefresh } from '../../composables/useMobilePullToRefresh'

const allUnitsKey = '__all_units__'
const { smAndDown: isMobile } = useDisplay()
const mobilePane = ref('list')
const activeTab = ref('structure')
const loading = ref(false)
const structureLoading = ref(false)
const errorMessage = ref('')
watchUiMessageSources([
  ['spool-check-error', 'error', errorMessage],
])
const payload = ref(null)
const selectedSpoolNo = ref('')
const selectedUnit = ref(allUnitsKey)
const pipelineSearch = ref('')
const appliedPipelineSearch = ref('')
const spoolModelCache = ref(new Map())
const structureViewer = ref(null)
const structureGridVisible = ref(false)
const structureRenderStats = ref({ total: 0, rendered: 0, unrendered: [] })
let spoolInfoController = null
let spoolInfoTimer = null
let spoolModelController = null
let spoolModelTimer = null
let pipelineSearchTimer = null
const spools = computed(() => payload.value?.spools || [])
function spoolUnitValue(spool) {
  return spool.unitNo || t('unassignedUnit')
}

const searchableSpools = computed(() => spools.value.map((spool) => ({
  spool,
  unitValue: spoolUnitValue(spool),
  pipelineSearchKey: String(spool.lineNo || spool.spoolNo || '').toLocaleLowerCase(),
})))

const unitOptions = computed(() => {
  const units = Array.from(new Set(searchableSpools.value.map((entry) => entry.unitValue)))
  return [
    { title: t('allUnits'), value: allUnitsKey },
    ...units.sort().map((unit) => ({ title: unit, value: unit })),
  ]
})
const filteredSpools = computed(() => {
  const keyword = appliedPipelineSearch.value
  return searchableSpools.value.reduce((matches, entry) => {
    if (selectedUnit.value !== allUnitsKey && entry.unitValue !== selectedUnit.value) {
      return matches
    }
    if (keyword && !entry.pipelineSearchKey.includes(keyword)) {
      return matches
    }
    matches.push(entry.spool)
    return matches
  }, [])
})
const selectedSpool = computed(() => {
  return spools.value.find((spool) => spool.spoolNo === selectedSpoolNo.value) || null
})

const spoolStats = computed(() => {
  const units = new Set()
  let welds = 0
  let issues = 0
  for (const spool of filteredSpools.value) {
    units.add(spoolUnitValue(spool))
    welds += Number(spool.weldCount || 0)
    issues += Number(spool.issueCount || 0)
  }
  return {
    unitCount: units.size,
    spoolCount: filteredSpools.value.length,
    welds,
    issues,
  }
})

function applyPipelineSearch(value) {
  if (pipelineSearchTimer) {
    window.clearTimeout(pipelineSearchTimer)
    pipelineSearchTimer = null
  }
  const keyword = String(value || '').trim().toLocaleLowerCase()
  if (!keyword) {
    appliedPipelineSearch.value = ''
    return
  }
  pipelineSearchTimer = window.setTimeout(() => {
    pipelineSearchTimer = null
    appliedPipelineSearch.value = keyword
  }, 250)
}

const weldColumns = computed(() => [
  { field: 'finalWeldNo', title: t('weldNo'), width: 110 },
  { field: 'jointType', title: t('joint'), width: 90 },
  { field: 'inchDiameterText', title: t('inchDiameter'), width: 90 },
  { field: 'material', title: t('material'), width: 100 },
  { field: 'materialCode1', title: `${t('materialCode')}1`, width: 220 },
  { field: 'materialCode2', title: `${t('materialCode')}2`, width: 220 },
  { field: 'coordinate', title: '焊点坐标', width: 220 },
])

const weldRows = computed(() => {
  return (selectedSpool.value?.welds || []).map((weld) => ({
    ...weld,
    finalWeldNo: weld.finalWeldNo || weld.initialWeldNo || '-',
    jointType: weld.jointType || '-',
    inchDiameterText: formatNumber(weld.inchDiameter),
    material: weld.material || '-',
    coordinate: weld.coordinate || '-',
  }))
})

const unrenderedComponentColumns = computed(() => [
  { field: 'type', title: '类型', width: 100 },
  { field: 'materialCode', title: t('materialCode'), width: 220 },
  { field: 'description', title: '描述', width: 240 },
  { field: 'spec', title: '规格', width: 110 },
  { field: 'reason', title: '未渲染原因', width: 200 },
  { field: 'id', title: '元件 ID', width: 360 },
])

const unrenderedComponentRows = computed(() => (
  structureRenderStats.value.unrendered || []
).map(({ component = {}, reason = '' }) => ({
  id: component.id || '-',
  type: component.type || '-',
  materialCode: component.materialCode || '-',
  description: component.materialDescription || component.description || component.name || '-',
  spec: component.materialSpecLabel || component.spec || '-',
  reason: reason || '元件几何信息不足',
})))

function updateStructureRenderStats(stats) {
  structureRenderStats.value = stats || { total: 0, rendered: 0, unrendered: [] }
}

async function loadSpoolInfo(options = {}) {
  if (spoolInfoTimer) {
    window.clearTimeout(spoolInfoTimer)
    spoolInfoTimer = null
  }
  spoolInfoController?.abort()
  spoolInfoController = null
  spoolModelController?.abort()
  spoolModelController = null
  if (spoolModelTimer) {
    window.clearTimeout(spoolModelTimer)
    spoolModelTimer = null
  }
  const controller = new AbortController()
  spoolInfoController = controller
  const projectId = selectedProjectId.value
  if (!selectedProjectId.value) {
    payload.value = null
    selectedSpoolNo.value = ''
    errorMessage.value = t('selectProjectOnHome')
    spoolInfoController = null
    loading.value = false
    return
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await fetchProjectSpools(projectId, {
      structureSpool: options.structureSpool,
      includeModel: false,
    }, {
      signal: controller.signal,
    })
    if (
      controller.signal.aborted
      || projectId !== selectedProjectId.value
    ) return
    payload.value = data
    spoolModelCache.value = new Map()
    structureRenderStats.value = { total: 0, rendered: 0, unrendered: [] }
    if (!options.preserveSelection) {
      selectedUnit.value = allUnitsKey
      selectedSpoolNo.value = data.spools?.[0]?.spoolNo || ''
    } else if (options.structureSpool) {
      selectedSpoolNo.value = options.structureSpool
    }
    if (selectedSpoolNo.value) {
      loadSpoolModel(selectedSpoolNo.value)
    }
  } catch (error) {
    if (error?.name === 'AbortError') return
    payload.value = null
    selectedSpoolNo.value = ''
    errorMessage.value = t('spoolCheckReadFailed', { message: error.message })
  } finally {
    if (spoolInfoController === controller) {
      spoolInfoController = null
      loading.value = false
    }
  }
}

function scheduleSpoolInfoLoad(options = {}) {
  if (spoolInfoTimer) {
    window.clearTimeout(spoolInfoTimer)
  }
  spoolInfoController?.abort()
  spoolInfoController = null
  spoolModelController?.abort()
  spoolModelController = null
  if (spoolModelTimer) {
    window.clearTimeout(spoolModelTimer)
    spoolModelTimer = null
  }
  loading.value = true
  spoolInfoTimer = window.setTimeout(() => {
    spoolInfoTimer = null
    loadSpoolInfo(options)
  }, 150)
}

function spoolCacheKey(spoolNo) {
  return `${selectedProjectId.value || ''}|${spoolNo || ''}`
}

function mergeSpoolDetail(spoolNo, detail, extraPayload = {}) {
  if (!payload.value || !detail) return
  payload.value = {
    ...payload.value,
    modelFile: extraPayload.modelFile || payload.value.modelFile,
    spools: (payload.value.spools || []).map((spool) => (
      spool.spoolNo === spoolNo
        ? { ...spool, ...detail, detailsLoaded: true, structureLoaded: true }
        : spool
    )),
  }
}

async function loadSpoolModel(spoolNo) {
  if (!selectedProjectId.value || !spoolNo) return
  if (spoolModelTimer) {
    window.clearTimeout(spoolModelTimer)
    spoolModelTimer = null
  }
  spoolModelController?.abort()
  const controller = new AbortController()
  spoolModelController = controller
  const projectId = selectedProjectId.value
  const cacheKey = spoolCacheKey(spoolNo)
  const cached = spoolModelCache.value.get(cacheKey)
  if (cached) {
    mergeSpoolDetail(spoolNo, cached.detail, cached.payload)
    spoolModelController = null
    structureLoading.value = false
    return
  }
  structureLoading.value = true
  try {
    const data = await fetchProjectSpools(projectId, {
      structureSpool: spoolNo,
      includeModel: true,
    }, {
      signal: controller.signal,
    })
    if (
      controller.signal.aborted
      || projectId !== selectedProjectId.value
      || spoolNo !== selectedSpoolNo.value
    ) return
    const detail = (data.spools || []).find((spool) => spool.spoolNo === spoolNo)
    if (detail) {
      spoolModelCache.value.set(cacheKey, { detail, payload: data })
      mergeSpoolDetail(spoolNo, detail, data)
    }
  } catch (error) {
    if (error?.name === 'AbortError') return
    errorMessage.value = t('spoolCheckReadFailed', { message: error.message })
  } finally {
    if (spoolModelController === controller) {
      spoolModelController = null
      structureLoading.value = false
    }
  }
}

function scheduleSpoolModelLoad(spoolNo) {
  if (spoolModelTimer) {
    window.clearTimeout(spoolModelTimer)
  }
  spoolModelController?.abort()
  spoolModelController = null
  structureLoading.value = true
  spoolModelTimer = window.setTimeout(() => {
    spoolModelTimer = null
    loadSpoolModel(spoolNo)
  }, 120)
}

function selectSpool(spool) {
  structureRenderStats.value = { total: 0, rendered: 0, unrendered: [] }
  selectedSpoolNo.value = spool.spoolNo
  scheduleSpoolModelLoad(spool.spoolNo)
  if (isMobile.value) mobilePane.value = 'detail'
}

function locateStructure() {
  structureViewer.value?.locateStructure()
}

function toggleStructureGrid() {
  structureGridVisible.value = structureViewer.value?.toggleGrid() ?? false
}

function formatNumber(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return value || '-'
  return Number.isInteger(number) ? String(number) : number.toFixed(3).replace(/0+$/, '').replace(/\.$/, '')
}

useMobilePullToRefresh(loadSpoolInfo)

onMounted(loadSpoolInfo)
watch(selectedProjectId, () => {
  mobilePane.value = 'list'
  scheduleSpoolInfoLoad()
})
watch(pipelineSearch, applyPipelineSearch)
watch(selectedUnit, () => {
  const currentStillVisible = filteredSpools.value.some((spool) => spool.spoolNo === selectedSpoolNo.value)
  const nextSpoolNo = currentStillVisible
    ? selectedSpoolNo.value
    : filteredSpools.value[0]?.spoolNo || ''
  if (nextSpoolNo === selectedSpoolNo.value) return
  selectedSpoolNo.value = nextSpoolNo
  if (nextSpoolNo) {
    scheduleSpoolModelLoad(nextSpoolNo)
  } else {
    spoolModelController?.abort()
    spoolModelController = null
    structureLoading.value = false
  }
})

onBeforeUnmount(() => {
  if (spoolInfoTimer) window.clearTimeout(spoolInfoTimer)
  if (spoolModelTimer) window.clearTimeout(spoolModelTimer)
  if (pipelineSearchTimer) window.clearTimeout(pipelineSearchTimer)
  spoolInfoController?.abort()
  spoolModelController?.abort()
})
</script>

<template>
  <SpoolCheckHeader :title="t('spoolCheck')" :description="t('spoolCheckDescription')">
    <template #actions>
      <v-btn class="desktop-refresh-action" prepend-icon="mdi-refresh" :loading="loading" @click="loadSpoolInfo">{{ t('refresh') }}</v-btn>
      <v-btn color="primary" prepend-icon="mdi-source-branch-check" :disabled="!selectedSpool">
        {{ t('checkCurrentSpool') }}
      </v-btn>
    </template>
  </SpoolCheckHeader>

  <v-alert v-if="errorMessage" :text="errorMessage" type="error" density="compact" class="status-alert" />

  <v-sheet class="spool-check-shell" color="transparent">
    <v-card
      v-show="!isMobile || mobilePane === 'list'"
      class="module-panel spool-list-panel"
      :loading="loading"
      :class="{ 'is-loading': loading }"
      variant="flat"
    >
      <div class="section-head">
        <div>
          <h2>{{ t('spoolList') }}</h2>
          <span>{{ payload?.projectName || t('currentProject') }}</span>
        </div>
      </div>
      <div class="spool-list-filters">
        <v-select
          v-model="selectedUnit"
          :items="unitOptions"
          density="compact"
          hide-details
          prepend-inner-icon="mdi-filter-outline"
        />
        <v-text-field
          data-tour="search-spool" v-model="pipelineSearch"
          :placeholder="t('searchPipelineNo')"
          density="compact"
          hide-details
          clearable
          prepend-inner-icon="mdi-magnify"
        />
      </div>

      <div class="spool-list-summary">
        <div>
          <span>{{ t('unitCount') }}</span>
          <strong>{{ spoolStats.unitCount }}</strong>
        </div>
        <div>
          <span>{{ t('spoolCount') }}</span>
          <strong>{{ spoolStats.spoolCount }}</strong>
        </div>
        <div>
          <span>{{ t('weldCount') }}</span>
          <strong>{{ spoolStats.welds }}</strong>
        </div>
      </div>

      <div v-if="!spools.length && !loading" class="spool-empty-state">
        <v-icon icon="mdi-pipe-disconnected" size="38" />
        <strong>{{ t('noSpoolData') }}</strong>
        <span>{{ t('noSpoolDataHint') }}</span>
      </div>

      <div v-else-if="!filteredSpools.length && !loading" class="spool-filter-empty">
        <v-icon icon="mdi-magnify-close" size="30" />
        <span>{{ t('noMatchingPipeline') }}</span>
      </div>

      <v-virtual-scroll
        v-else
        :items="filteredSpools"
        :item-height="66"
        item-key="spoolNo"
        class="spool-list"
      >
        <template #default="{ item: spool }">
          <div class="spool-list-row">
            <button
              type="button"
              class="spool-list-item"
              :class="{ 'is-active': selectedSpool?.spoolNo === spool.spoolNo }"
              data-tour="select-spool" @click="selectSpool(spool)"
            >
              <div>
                <strong>{{ spool.lineNo || t('missingLineNo') }}</strong>
                <span>{{ spoolUnitValue(spool) }} / IDF {{ spool.modelMatchCount || 0 }} {{ $label("元件") }}</span>
              </div>
              <div class="spool-list-meta">
                <span>{{ spool.weldCount }} {{ t('welds') }}</span>
                <span :class="{ 'has-issues': spool.issueCount }">{{ t('issueCount', { count: spool.issueCount }) }}</span>
              </div>
            </button>
          </div>
        </template>
      </v-virtual-scroll>
    </v-card>

    <v-card
      v-show="!isMobile || mobilePane === 'detail'"
      class="module-panel spool-detail-panel"
      :loading="loading || structureLoading"
      variant="flat"
    >
      <button
        v-if="isMobile"
        class="mobile-spool-back"
        type="button"
        @click="mobilePane = 'list'"
      >
        <v-icon icon="mdi-arrow-left" size="20" />
        <span>{{ t('spoolList') }}</span>
        <strong>{{ selectedSpool?.lineNo || selectedSpool?.spoolNo || '' }}</strong>
      </button>
      <div class="spool-summary">
        <div>
          <span>{{ t('currentSpool') }}</span>
          <strong>{{ selectedSpool?.lineNo || t('unselected') }}</strong>
        </div>
        <div>
          <span>{{ t('unitNo') }}</span>
          <strong>{{ selectedSpool?.unitNo || '-' }}</strong>
        </div>
        <div>
          <span>{{ t('weldCount') }}</span>
          <strong>{{ selectedSpool?.weldCount || 0 }}</strong>
        </div>
        <div>
          <span>{{ t('issues') }}</span>
          <strong>{{ selectedSpool?.issueCount || 0 }}</strong>
        </div>
      </div>

      <div class="spool-toolbar">
        <div>
          <v-chip size="small" color="primary" variant="tonal">{{ payload?.source || 'database' }}</v-chip>
          <v-chip size="small" color="info" variant="tonal">
            {{ t('weldInitializationData') }}
          </v-chip>
          <v-chip size="small" :color="selectedSpool?.modelMatchCount ? 'success' : 'warning'" variant="tonal">
            {{ structureLoading ? $label('IDF加载中') : `IDF ${selectedSpool?.modelMatchCount || 0}` }}
          </v-chip>
          <v-chip size="small" :color="selectedSpool?.issueCount ? 'warning' : 'success'" variant="tonal">
            {{ selectedSpool?.issueCount ? t('needsAttention') : t('checkPassed') }}
          </v-chip>
        </div>
        <div>
          <v-btn
            icon="mdi-crosshairs-gps"
            size="small"
            variant="tonal"
            v-tooltip:bottom="$label('定位结构')"
            :aria-label="$label(&quot;定位结构&quot;)"
            :disabled="!selectedSpool?.components?.length || activeTab !== 'structure'"
            data-tour="locate-spool" @click="locateStructure"
          />
          <v-btn
            :icon="structureGridVisible ? 'mdi-grid-off' : 'mdi-grid'"
            size="small"
            variant="tonal"
            v-tooltip:bottom="structureGridVisible ? $label('隐藏网格线') : $label('显示网格线')"
            :aria-label="structureGridVisible ? $label('隐藏网格线') : $label('显示网格线')"
            :disabled="!selectedSpool?.components?.length || activeTab !== 'structure'"
            @click="toggleStructureGrid"
          />
        </div>
      </div>

      <v-tabs v-model="activeTab" density="compact" color="primary" class="spool-tabs">
        <v-tab value="structure">{{ t('structure') }}</v-tab>
        <v-tab value="welds">{{ t('welds') }}</v-tab>
        <v-tab value="documentation">{{ t('documentation') }}</v-tab>
      </v-tabs>

      <v-window v-model="activeTab">
        <v-window-item value="structure">
          <SpoolStructureViewer
            ref="structureViewer"
            :spool="selectedSpool"
            @render-stats="updateStructureRenderStats"
          />
        </v-window-item>

        <v-window-item value="welds">
          <DataVTable
            class="spool-vtable"
            :records="weldRows"
            :columns="weldColumns"
            :height="560"
            :empty-text="t('noSpoolWelds')"
          />
          <v-alert
            v-if="unrenderedComponentRows.length"
            class="unrendered-component-alert"
            type="warning"
            density="compact"
            variant="tonal"
          > {{ $label("当前管线有") }} {{ unrenderedComponentRows.length }} {{ $label("个 IDF 元件未在结构中渲染。它们没有可用空间坐标或几何信息，且无法可靠关联到具体焊口。") }} </v-alert>
          <DataVTable
            v-if="unrenderedComponentRows.length"
            class="spool-vtable unrendered-component-table"
            :records="unrenderedComponentRows"
            :columns="unrenderedComponentColumns"
            :height="260"
            empty-text="没有未渲染元件"
          />
        </v-window-item>

        <v-window-item value="documentation">
          <div class="spool-rules">
            <v-card class="spool-rule-card" variant="flat">
              <h2>{{ t('dataSource') }}</h2>
              <div class="spool-rule-line">{{ t('weldInitializationData') }}{{ $label("（仅取管线号）：") }}{{ payload?.files?.initializationLibrary?.exists ? t('ready') : t('notFound') }}</div>
              <div class="spool-rule-line">{{ $label("IDF模型：") }}{{ payload?.modelFile?.exists ? t('ready') : t('notFound') }}</div>
              <div class="spool-rule-line">{{ $label("IDF总元件：") }}{{ structureRenderStats.total || selectedSpool?.components?.length || 0 }}</div>
              <div class="spool-rule-line">{{ $label("结构已绘制：") }}{{ structureRenderStats.rendered || 0 }}</div>
              <div class="spool-rule-line">{{ $label("未渲染元件：") }}{{ unrenderedComponentRows.length }}</div>
              <div class="spool-rule-line">{{ $label("渲染策略：加载当前管线全部元件，不设置数量截断；无坐标元件不伪造空间位置。") }}</div>
            </v-card>
            <v-card class="spool-rule-card" variant="flat">
              <h2>{{ t('checkOverview') }}</h2>
              <div v-if="selectedSpool?.issues?.length" class="spool-issue-list">
                <v-alert
                  v-for="issue in selectedSpool.issues"
                  :key="issue.message"
                  :type="issue.level === 'error' ? 'error' : 'warning'"
                  density="compact"
                  variant="tonal"
                >
                  {{ issue.message }}
                </v-alert>
              </div>
              <div v-else class="spool-rule-empty">{{ t('noSpoolIssues') }}</div>
            </v-card>
          </div>
        </v-window-item>
      </v-window>
    </v-card>
  </v-sheet>
</template>

<style scoped>
.spool-check-shell {
  display: grid;
  grid-template-columns: minmax(300px, 380px) minmax(0, 1fr);
  gap: 16px;
}

.spool-list-panel,
.spool-detail-panel {
  position: relative;
  min-height: calc(100vh - 132px);
}

.spool-list-summary,
.spool-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 14px;
}

.spool-summary {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.spool-list-summary > div,
.spool-summary > div {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
}

.spool-list-summary span,
.spool-summary span,
.spool-list-summary strong,
.spool-summary strong {
  display: block;
}

.spool-list-summary span,
.spool-summary span {
  color: var(--muted);
  font-size: 12px;
}

.spool-list-summary strong,
.spool-summary strong {
  margin-top: 5px;
  color: var(--strong);
  font-size: 16px;
  overflow-wrap: anywhere;
}

.spool-empty-state {
  display: grid;
  min-height: 420px;
  align-content: center;
  justify-items: center;
  gap: 8px;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
  color: var(--muted);
  text-align: center;
}

.spool-empty-state strong {
  color: var(--strong);
  font-size: 15px;
}

.spool-empty-state span {
  max-width: 320px;
  font-size: 13px;
  line-height: 1.6;
}

.spool-list-filters {
  display: grid;
  gap: 10px;
  margin-bottom: 12px;
}

.mobile-spool-back {
  display: grid;
  grid-template-columns: 24px auto minmax(0, 1fr);
  gap: 8px;
  align-items: center;
  width: 100%;
  min-height: 46px;
  margin-bottom: 12px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
  color: var(--primary);
  font: inherit;
  text-align: left;
}

.mobile-spool-back span {
  font-size: 13px;
  font-weight: 800;
}

.mobile-spool-back strong {
  min-width: 0;
  overflow: hidden;
  color: var(--strong);
  font-size: 13px;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spool-filter-empty {
  display: grid;
  min-height: 180px;
  align-content: center;
  justify-items: center;
  gap: 8px;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
  color: var(--muted);
  font-size: 13px;
  text-align: center;
}

.spool-list {
  height: calc(100vh - 310px);
  min-height: 180px;
  overflow: auto;
}

.spool-list-row {
  padding-bottom: 8px;
}

.spool-list-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
  width: 100%;
  min-height: 58px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: inherit;
  cursor: pointer;
  text-align: left;
}

.spool-list-item.is-active {
  border-color: color-mix(in srgb, var(--primary) 62%, var(--line));
  background: color-mix(in srgb, var(--primary) 9%, var(--panel));
}

.spool-list-item strong,
.spool-list-item span {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spool-list-item strong {
  color: var(--strong);
  font-size: 14px;
}

.spool-list-item span,
.spool-list-meta {
  color: var(--muted);
  font-size: 12px;
}

.spool-list-meta {
  display: grid;
  gap: 4px;
  justify-items: end;
}

.spool-list-meta .has-issues {
  color: #d97706;
  font-weight: 800;
}

.spool-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.spool-toolbar > div {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}

.spool-tabs {
  border-bottom: 1px solid var(--line);
}

.spool-vtable {
  margin-top: 16px;
}

.unrendered-component-alert {
  margin-top: 14px;
}

.unrendered-component-table {
  margin-top: 10px;
}

.spool-rules {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 16px;
}

.spool-rule-card {
  min-height: 118px;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
}

.spool-rules h2 {
  margin: 0 0 12px;
  color: var(--strong);
  font-size: 15px;
}

.spool-rule-line,
.spool-rule-empty {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.spool-issue-list {
  display: grid;
  gap: 8px;
}

@media (max-width: 1100px) {
  .spool-check-shell,
  .spool-rules {
    grid-template-columns: 1fr;
  }

  .spool-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
