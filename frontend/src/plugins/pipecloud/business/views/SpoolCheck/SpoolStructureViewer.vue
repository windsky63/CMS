<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import CameraControls from 'camera-controls'
import { createPipeComponentRenderer, normalizePipeComponent } from '../../services/pipeComponentRenderer'
import { t } from '../../services/pipecloudState'

CameraControls.install({ THREE })

const props = defineProps({
  spool: { type: Object, default: null },
})
const emit = defineEmits(['render-stats'])

const host = ref(null)
let scene = null
let camera = null
let renderer = null
let controls = null
let resizeObserver = null
let animationFrame = 0
let componentGroup = null
let gridHelper = null
let selectionHelper = null
let pointerDownPosition = null
let controlReferenceSize = 34
const timer = new THREE.Timer()

const gridVisible = ref(false)
const selectedComponent = ref(null)

const components = computed(() => props.spool?.components || [])
const renderableCount = computed(() => components.value.filter((component) => componentPoints(component).length > 0).length)
const hasModel = computed(() => renderableCount.value > 0)

function initScene() {
  if (!host.value || renderer) return
  scene = new THREE.Scene()
  scene.background = new THREE.Color(0xf7f9fb)

  camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100000)
  camera.position.set(18, 14, 22)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false })
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  host.value.appendChild(renderer.domElement)

  controls = new CameraControls(camera, renderer.domElement)
  controls.smoothTime = 0.12
  controls.draggingSmoothTime = 0.06
  controls.dollyToCursor = true
  controls.infinityDolly = true
  controls.dollySpeed = 3.2
  controls.truckSpeed = 3.4
  controls.minDistance = 0.01
  controls.maxDistance = Infinity
  controls.mouseButtons.left = CameraControls.ACTION.ROTATE
  controls.mouseButtons.middle = CameraControls.ACTION.TRUCK
  controls.mouseButtons.wheel = CameraControls.ACTION.DOLLY
  controls.mouseButtons.right = CameraControls.ACTION.TRUCK

  scene.add(new THREE.HemisphereLight(0xffffff, 0xd7dee8, 2.4))
  const keyLight = new THREE.DirectionalLight(0xffffff, 2.6)
  keyLight.position.set(16, 28, 20)
  scene.add(keyLight)
  const fillLight = new THREE.DirectionalLight(0xdbeafe, 1.1)
  fillLight.position.set(-18, 14, -12)
  scene.add(fillLight)

  gridHelper = new THREE.GridHelper(80, 40, 0x94a3b8, 0xd5dce6)
  gridHelper.position.y = -0.02
  gridHelper.visible = gridVisible.value
  scene.add(gridHelper)

  renderer.domElement.addEventListener('pointerdown', handlePointerDown)
  renderer.domElement.addEventListener('pointerup', handlePointerUp)

  resizeObserver = new ResizeObserver(resizeScene)
  resizeObserver.observe(host.value)
  resizeScene()
  animate()
}

function resizeScene() {
  if (!host.value || !renderer || !camera) return
  const rect = host.value.getBoundingClientRect()
  const width = Math.max(rect.width, 1)
  const height = Math.max(rect.height, 1)
  renderer.setSize(width, height, false)
  camera.aspect = width / height
  camera.updateProjectionMatrix()
}

function animate(timestamp) {
  animationFrame = window.requestAnimationFrame(animate)
  timer.update(timestamp)
  if (controls) {
    const nearThreshold = Math.max(controlReferenceSize * 0.08, 0.1)
    const distance = Math.max(controls.distance, controls.minDistance, 0.001)
    const nearFactor = Math.max(1, nearThreshold / distance)
    controls.dollySpeed = THREE.MathUtils.clamp(3.2 * Math.sqrt(nearFactor), 3.2, 12)
    controls.truckSpeed = THREE.MathUtils.clamp(3.4 * nearFactor, 3.4, 240)
    controls.update(Math.min(timer.getDelta(), 0.1))
  }
  renderer?.render(scene, camera)
}

function renderComponents() {
  if (!scene) return
  clearSelection()
  if (componentGroup) {
    scene.remove(componentGroup)
    disposeObject(componentGroup)
    componentGroup = null
  }
  const normalized = components.value.map((component) => normalizePipeComponent(component))
  const renderable = normalized.filter((component) => componentPoints(component).length > 0)
  if (!renderable.length) {
    emit('render-stats', {
      total: normalized.length,
      rendered: 0,
      unrendered: normalized.map((component) => ({ component, reason: 'IDF 未提供空间坐标' })),
    })
    return
  }

  const points = renderable.flatMap(componentPoints)
  const center = averagePoint(points)
  const bounds = pointBounds(points)
  const size = Math.max(bounds.maxRange, 1)
  const scale = 34 / size
  const connectionRefsByPoint = buildConnectionRefs(renderable)
  const pipeRenderer = createPipeComponentRenderer({
    center: new THREE.Vector3(center[0], center[1], center[2]),
    scale,
    defaultRadius: Math.max(size * scale * 0.0008, 0.06),
    connectionRefsByPoint,
  })
  componentGroup = new THREE.Group()
  componentGroup.name = 'spool-components'
  const unrendered = []
  normalized.forEach((component) => {
    if (!componentPoints(component).length) {
      unrendered.push({ component, reason: 'IDF 未提供空间坐标' })
      return
    }
    const object = pipeRenderer.createComponentObject(component)
    if (!object) {
      unrendered.push({
        component,
        reason: component.hideInModel ? 'IDF 标记为不在模型中显示' : '元件几何信息不足',
      })
      return
    }
    componentGroup.add(object)
  })
  scene.add(componentGroup)
  emit('render-stats', {
    total: normalized.length,
    rendered: componentGroup.children.length,
    unrendered,
  })
  frameObject(componentGroup)
}

function locateStructure() {
  if (componentGroup) frameObject(componentGroup)
}

function toggleGrid() {
  gridVisible.value = !gridVisible.value
  if (gridHelper) gridHelper.visible = gridVisible.value
  return gridVisible.value
}

defineExpose({ locateStructure, toggleGrid })

function handlePointerDown(event) {
  if (event.button !== 0) return
  pointerDownPosition = { x: event.clientX, y: event.clientY }
}

function handlePointerUp(event) {
  if (!pointerDownPosition || event.button !== 0) return
  const distance = Math.hypot(
    event.clientX - pointerDownPosition.x,
    event.clientY - pointerDownPosition.y,
  )
  pointerDownPosition = null
  if (distance > 5) return
  selectComponentAt(event.clientX, event.clientY)
}

function selectComponentAt(clientX, clientY) {
  if (!renderer || !camera || !componentGroup) return
  const rect = renderer.domElement.getBoundingClientRect()
  const pointer = new THREE.Vector2(
    ((clientX - rect.left) / rect.width) * 2 - 1,
    -((clientY - rect.top) / rect.height) * 2 + 1,
  )
  const raycaster = new THREE.Raycaster()
  raycaster.setFromCamera(pointer, camera)
  const hit = raycaster.intersectObject(componentGroup, true)
    .find((item) => item.object?.userData?.component)
  if (!hit) {
    clearSelection()
    return
  }

  const component = hit.object.userData.component
  selectedComponent.value = component
  if (selectionHelper) scene.remove(selectionHelper)
  const selectedObject = topLevelComponentObject(hit.object)
  selectionHelper = new THREE.BoxHelper(selectedObject, 0x2563eb)
  selectionHelper.material.depthTest = false
  selectionHelper.material.transparent = true
  selectionHelper.material.opacity = 0.9
  selectionHelper.renderOrder = 10
  scene.add(selectionHelper)
}

function topLevelComponentObject(object) {
  let current = object
  while (current.parent && current.parent !== componentGroup) current = current.parent
  return current
}

function clearSelection() {
  selectedComponent.value = null
  if (selectionHelper && scene) {
    scene.remove(selectionHelper)
    selectionHelper.geometry?.dispose?.()
    selectionHelper.material?.dispose?.()
  }
  selectionHelper = null
}

function displayValue(value) {
  return value === null || value === undefined || value === '' ? '-' : value
}

function componentPoints(component) {
  const points = []
  if (isPoint(component.start)) points.push(component.start)
  if (isPoint(component.end)) points.push(component.end)
  if (isPoint(component.displayStart)) points.push(component.displayStart)
  for (const segment of component.segments || []) {
    if (isPoint(segment.start)) points.push(segment.start)
    if (isPoint(segment.end)) points.push(segment.end)
  }
  return points
}

function isPoint(point) {
  return Array.isArray(point)
    && point.length >= 3
    && point.slice(0, 3).every((value) => Number.isFinite(Number(value)))
}

function averagePoint(points) {
  if (!points.length) return [0, 0, 0]
  const total = points.reduce((sum, point) => [sum[0] + Number(point[0] || 0), sum[1] + Number(point[1] || 0), sum[2] + Number(point[2] || 0)], [0, 0, 0])
  return total.map((value) => value / points.length)
}

function pointBounds(points) {
  if (!points.length) return { maxRange: 1 }
  const mins = [Infinity, Infinity, Infinity]
  const maxs = [-Infinity, -Infinity, -Infinity]
  points.forEach((point) => {
    for (let index = 0; index < 3; index += 1) {
      const value = Number(point[index] || 0)
      mins[index] = Math.min(mins[index], value)
      maxs[index] = Math.max(maxs[index], value)
    }
  })
  return { maxRange: Math.max(maxs[0] - mins[0], maxs[1] - mins[1], maxs[2] - mins[2]) }
}

function buildConnectionRefs(items) {
  const refs = new Map()
  items.forEach((component) => {
    ;[component.start, component.end, component.displayStart].filter(isPoint).forEach((point) => {
      const key = point.map((value) => Number(value).toFixed(3)).join(',')
      const list = refs.get(key) || []
      list.push({ component })
      refs.set(key, list)
    })
  })
  return refs
}

function frameObject(object) {
  const box = new THREE.Box3().setFromObject(object)
  if (box.isEmpty()) return
  const size = box.getSize(new THREE.Vector3())
  const center = box.getCenter(new THREE.Vector3())
  const maxSize = Math.max(size.x, size.y, size.z, 1)
  controlReferenceSize = maxSize
  const cameraPosition = new THREE.Vector3(
    center.x + maxSize * 1.25,
    center.y + maxSize * 0.9,
    center.z + maxSize * 1.55,
  )
  camera.near = Math.max(maxSize / 5000, 0.001)
  camera.far = maxSize * 50
  camera.updateProjectionMatrix()
  controls.setLookAt(
    cameraPosition.x,
    cameraPosition.y,
    cameraPosition.z,
    center.x,
    center.y,
    center.z,
    false,
  )
}

function disposeObject(object) {
  object.traverse((child) => {
    child.geometry?.dispose?.()
  })
}

onMounted(async () => {
  await nextTick()
  timer.connect(document)
  initScene()
  renderComponents()
})

watch(components, () => {
  nextTick(renderComponents)
})

onBeforeUnmount(() => {
  if (animationFrame) window.cancelAnimationFrame(animationFrame)
  timer.dispose()
  resizeObserver?.disconnect()
  controls?.dispose()
  renderer?.domElement?.removeEventListener('pointerdown', handlePointerDown)
  renderer?.domElement?.removeEventListener('pointerup', handlePointerUp)
  clearSelection()
  if (componentGroup) disposeObject(componentGroup)
  renderer?.dispose()
  renderer?.domElement?.remove()
  scene = null
  camera = null
  renderer = null
  controls = null
  gridHelper = null
})
</script>

<template>
  <div class="spool-structure-viewer">
    <div class="spool-structure-stage">
      <div ref="host" class="spool-structure-canvas" />
      <div v-if="!hasModel" class="spool-structure-empty">
        <v-icon icon="mdi-cube-off-outline" size="42" />
        <strong>{{ $label("暂无可渲染结构") }}</strong>
        <span>{{ t('spoolStructureDataHint') }}</span>
      </div>
    </div>

    <div class="component-detail-panel">
      <div v-if="selectedComponent" class="component-detail-content">
        <div class="selected-component-summary">
          <span>{{ $label("模型元件") }}</span>
          <strong>{{ displayValue(selectedComponent.materialDescription || selectedComponent.description || selectedComponent.name || selectedComponent.type) }}</strong>
          <small>{{ displayValue(selectedComponent.materialCode || selectedComponent.id) }}</small>
        </div>
        <div class="selected-component-details">
          <span>{{ $label("管线：") }}{{ displayValue(selectedComponent.pipelineName || selectedComponent.lineNo) }}</span>
          <span>{{ $label("类型：") }}{{ displayValue(selectedComponent.type) }}</span>
          <span>{{ $label("规格：") }}{{ displayValue(selectedComponent.spec || selectedComponent.nominalSize) }}</span>
          <span>{{ $label("元件 ID：") }}{{ displayValue(selectedComponent.id) }}</span>
        </div>
      </div>
      <div v-else class="component-detail-placeholder">
        <v-icon
          icon="mdi-cursor-default-click-outline"
          size="22"
          role="img"
          :aria-label="$label(&quot;选择元件以查看模型信息&quot;)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.spool-structure-viewer {
  margin-top: 16px;
}

.spool-structure-stage {
  position: relative;
  height: 560px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #f7f9fb;
}

.spool-structure-canvas {
  width: 100%;
  height: 100%;
}

.spool-structure-empty {
  position: absolute;
  inset: 0;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 8px;
  background:
    linear-gradient(color-mix(in srgb, var(--line) 60%, transparent) 1px, transparent 1px),
    linear-gradient(90deg, color-mix(in srgb, var(--line) 60%, transparent) 1px, transparent 1px),
    color-mix(in srgb, var(--panel-soft) 86%, transparent);
  background-size: 48px 48px;
  color: var(--muted);
  text-align: center;
}

.spool-structure-empty strong {
  color: var(--strong);
  font-size: 15px;
}

.spool-structure-empty span {
  max-width: 420px;
  font-size: 13px;
  line-height: 1.6;
}

.component-detail-panel {
  min-height: 118px;
  max-height: 240px;
  margin-top: 12px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
}

.component-detail-placeholder {
  display: flex;
  min-height: 116px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: var(--muted);
  font-size: 13px;
}

.component-detail-content {
  display: grid;
  grid-template-columns: minmax(160px, 220px) minmax(0, 1fr);
  min-height: 100%;
}

.selected-component-summary {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 5px;
  padding: 16px;
  border-right: 1px solid var(--line);
  background: color-mix(in srgb, var(--panel-soft) 70%, #fff);
}

.selected-component-summary span,
.selected-component-summary small {
  color: var(--muted);
  font-size: 12px;
}

.selected-component-summary strong {
  color: var(--strong);
  font-size: 14px;
}

.selected-component-details {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 18px;
  padding: 16px;
  font-size: 12px;
}

.selected-component-details span {
  color: var(--muted);
}

@media (max-width: 760px) {
  .spool-structure-stage {
    height: min(480px, 58dvh);
    min-height: 320px;
  }

  .component-detail-content {
    grid-template-columns: 1fr;
  }

  .selected-component-summary {
    border-right: 0;
    border-bottom: 1px solid var(--line);
  }

  .component-detail-panel {
    max-height: 320px;
  }
}
</style>
