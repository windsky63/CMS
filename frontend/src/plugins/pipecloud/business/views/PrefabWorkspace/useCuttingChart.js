import * as VTable from '@visactor/vtable'
import { FilterPlugin } from '@visactor/vtable-plugins'
import { getBasicVTableTheme, getVTablePalette, vTableThemeKey } from '../../services/vtableTheme'
import { attachVTableColumnSelectionCount, createVTableSelectionLayout } from '../../services/vtableSelectionCount'
import { nextTick, ref, watch, onBeforeUnmount } from 'vue'
import { t } from '../../services/pipecloudState'

export function useCuttingChart(cuttingData, showCuttingChart) {
  const cuttingTableContainer = ref(null)
  const cuttingTooltip = ref({
    visible: false,
    x: 0,
    y: 0,
    title: '',
    lines: [],
  })
  let cuttingVTable = null
  let releaseCuttingSelectionCount = null
  const cuttingSegmentHitBoxes = new Map()
  const cuttingSegmentMinWidth = 40
  const cuttingMergeThreshold = 8
  let resizeObserver = null
  function formatLength(length) {
    const number = Number(length)
    if (!Number.isFinite(number)) return '-'
    return `${number.toFixed(number % 1 === 0 ? 0 : 3)} m`
  }

  function formatCutLength(length) {
    const number = Number(length)
    if (!Number.isFinite(number)) return '-'
    return number.toFixed(number % 1 === 0 ? 0 : 3)
  }

  function formatCutLengthWithUnit(length) {
    return `${formatCutLength(length)} m`
  }

  function formatCutLengthInMillimeters(length) {
    const number = Number(length)
    if (!Number.isFinite(number)) return '-'
    return String(Math.round(number * 1000))
  }

  function hideCuttingTooltip() {
    cuttingTooltip.value = {
      visible: false,
      x: 0,
      y: 0,
      title: '',
      lines: [],
    }
  }

  function showCuttingTooltip(event, segment, pipe) {
    const nativeEvent = event?.event || event?.nativeEvent || event
    const clientX = nativeEvent?.clientX ?? 0
    const clientY = nativeEvent?.clientY ?? 0
    const isRemaining = segment.type === 'remaining'
    const tooltipWidth = 220
    const tooltipHeight = isRemaining ? 132 : 124
    const margin = 12
    const preferredX = clientX + 14
    const preferredY = clientY + 14
    const maxX = window.innerWidth - tooltipWidth - margin
    const maxY = window.innerHeight - tooltipHeight - margin
    cuttingTooltip.value = {
      visible: true,
      x: Math.max(margin, Math.min(preferredX, maxX)),
      y: Math.max(margin, Math.min(preferredY, maxY)),
      title: isRemaining ? t('remainingMaterial') : t('cutSegmentTitle', { index: segment.index }),
      lines: isRemaining
        ? [
            t('remainingLengthLine', { value: formatCutLengthWithUnit(segment.length) }),
            t('pipeNoLine', { value: pipe.pipeNo || '-' }),
            t('originalLengthLine', { value: formatCutLengthWithUnit(pipe.originalLength) }),
            t('utilizationLine', { value: pipe.utilization }),
          ]
        : segment.count > 1
          ? [
              t('singleDesignLengthLine', { value: formatCutLengthWithUnit(segment.length) }),
              t('mergedSegmentCountLine', { count: segment.count }),
              t('totalDesignLengthLine', { value: formatCutLengthWithUnit(segment.totalLength) }),
              t('totalConsumedLengthLine', { value: formatCutLengthWithUnit(segment.consumedLength) }),
              t('totalCuttingAllowanceLine', { value: formatCutLengthWithUnit(segment.lossLength) }),
              t('pipeNoLine', { value: pipe.pipeNo || '-' }),
            ]
        : [
            t('designLengthLine', { value: formatCutLengthWithUnit(segment.length) }),
            t('consumedLengthLine', { value: formatCutLengthWithUnit(segment.consumedLength) }),
            t('cuttingAllowanceLine', { value: formatCutLengthWithUnit(segment.lossLength) }),
            t('pipeNoLine', { value: pipe.pipeNo || '-' }),
          ],
    }
  }

  function releaseCuttingVTable() {
    if (cuttingVTable) {
      cuttingVTable.release()
      cuttingVTable = null
    }
    releaseCuttingSelectionCount?.()
    releaseCuttingSelectionCount = null
    cuttingSegmentHitBoxes.clear()
    hideCuttingTooltip()
  }

  function cuttingVTableRecords() {
    return cuttingData.value.rows.map((pipe) => ({
      inventoryType: pipe.inventoryType || '-',
      materialCode: pipe.materialCode,
      pipeNo: pipe.pipeNo || '-',
      originalLength: formatLength(pipe.originalLength),
      remainingLength: formatLength(pipe.remainingLength),
      cutSegments: pipe,
    }))
  }

  function cuttingSegmentElements(args) {
    const palette = getVTablePalette()
    const pipe = args.dataValue
    const cellWidth = args.table.getColWidth(args.col)
    const cellHeight = args.table.getRowHeight(args.row)
    const barX = 10
    const barY = Math.max((cellHeight - 28) / 2, 5)
    const barHeight = 28
    const barWidth = Math.max(cellWidth - 20, 80)
    const hitKey = `${args.col}:${args.row}`
    const hitBoxes = []
    const elements = [{
      type: 'rect',
      x: barX,
      y: barY,
      width: barWidth,
      height: barHeight,
      fill: palette.underlay,
      stroke: palette.frameLine,
      radius: 4,
    }]

    if (!pipe?.segments?.length || !pipe.originalLength) {
      cuttingSegmentHitBoxes.set(hitKey, { pipe, boxes: hitBoxes })
      return { elements, expectedHeight: 44, expectedWidth: cellWidth, renderDefault: false }
    }

    const displaySegments = buildDisplaySegments(pipe.segments)
    const displayWidths = calculateSegmentDisplayWidths(displaySegments, pipe.originalLength, barWidth)
    let x = barX
    displaySegments.forEach((segment, index) => {
      const isLast = index === displaySegments.length - 1
      const segmentWidth = isLast ? Math.max(barX + barWidth - x, 0) : Math.min(displayWidths[index], barX + barWidth - x)
      if (segmentWidth <= 0) return

      hitBoxes.push({
        segment,
        x1: x,
        x2: x + segmentWidth,
      })

      elements.push({
        type: 'rect',
        x,
        y: barY,
        width: segmentWidth,
        height: barHeight,
        fill: segment.type === 'cut' ? palette.cutFill : palette.remainingFill,
        stroke: palette.segmentStroke,
        lineWidth: 3,
        radius: 2,
      })

      if (segmentWidth >= 24) {
        elements.push({
          type: 'text',
          x: x + segmentWidth / 2,
          y: barY + barHeight / 2,
          text: formatSegmentLabel(segment),
          fill: palette.segmentText,
          fontSize: 12,
          fontWeight: segment.type === 'cut' ? 700 : 500,
          textAlign: 'center',
          textBaseline: 'middle',
          maxLineWidth: Math.max(segmentWidth - 6, 0),
          ellipsis: true,
        })
      }

      x += segmentWidth
    })

    cuttingSegmentHitBoxes.set(hitKey, { pipe, boxes: hitBoxes })
    return { elements, expectedHeight: 44, expectedWidth: cellWidth, renderDefault: false }
  }

  function buildDisplaySegments(segments) {
    const cutSegments = segments.filter((segment) => segment.type === 'cut')
    if (cutSegments.length <= cuttingMergeThreshold) return segments

    const mergedCuts = []
    const mergedByLength = new Map()

    cutSegments.forEach((segment) => {
      const lengthKey = String(Math.round(Number(segment.length) * 1000))
      const existing = mergedByLength.get(lengthKey)
      if (existing) {
        existing.count += 1
        existing.totalLength += Number(segment.length) || 0
        existing.consumedLength += Number(segment.consumedLength) || 0
        existing.lossLength += Number(segment.lossLength) || 0
        return
      }

      const merged = {
        ...segment,
        count: 1,
        totalLength: Number(segment.length) || 0,
        consumedLength: Number(segment.consumedLength) || 0,
        lossLength: Number(segment.lossLength) || 0,
        label: Number(segment.length) || 0,
      }
      mergedByLength.set(lengthKey, merged)
      mergedCuts.push(merged)
    })

    const remainingSegments = segments.filter((segment) => segment.type === 'remaining')
    return [...mergedCuts, ...remainingSegments]
  }

  function formatSegmentLabel(segment) {
    const label = formatCutLengthInMillimeters(segment.label)
    return segment.count > 1 ? `${label}x${segment.count}` : label
  }

  function calculateSegmentDisplayWidths(segments, originalLength, barWidth) {
    if (!segments.length || originalLength <= 0) return []

    const rawWidths = segments.map((segment) => {
      return (Number(segment.consumedLength || segment.length) / originalLength) * barWidth
    })

    if (segments.length * cuttingSegmentMinWidth > barWidth) {
      return segments.map(() => barWidth / segments.length)
    }

    const widths = rawWidths.slice()
    const fixed = new Set()

    while (true) {
      let changed = false
      widths.forEach((width, index) => {
        if (!fixed.has(index) && width < cuttingSegmentMinWidth) {
          widths[index] = cuttingSegmentMinWidth
          fixed.add(index)
          changed = true
        }
      })

      const fixedTotal = Array.from(fixed).reduce((total, index) => total + widths[index], 0)
      const flexibleIndexes = widths.map((_, index) => index).filter((index) => !fixed.has(index))
      const flexibleRawTotal = flexibleIndexes.reduce((total, index) => total + rawWidths[index], 0)
      const flexibleWidth = Math.max(barWidth - fixedTotal, 0)

      flexibleIndexes.forEach((index) => {
        widths[index] = flexibleRawTotal > 0 ? (rawWidths[index] / flexibleRawTotal) * flexibleWidth : 0
      })

      if (!changed || !flexibleIndexes.length) break
    }

    const total = widths.reduce((sum, width) => sum + width, 0)
    const diff = barWidth - total
    if (Math.abs(diff) > 0.01 && widths.length) {
      widths[widths.length - 1] += diff
    }
    return widths
  }

  function cuttingChartColumnWidth() {
    const containerWidth = cuttingTableContainer.value?.clientWidth || 1240
    return Math.max(containerWidth - 100 - 170 - 120 - 130 - 130 - 6, 620)
  }

  function cuttingVTableOptions() {
    const filterPlugin = new FilterPlugin({
      filterModes: ['byValue'],
    })
    const theme = getBasicVTableTheme()

    return {
      records: cuttingVTableRecords(),
      columns: [
        { field: 'inventoryType', title: t('inventoryType'), width: 100, sort: true, filter: true },
        { field: 'materialCode', title: t('materialCode'), width: 170, sort: true, filter: true },
        { field: 'pipeNo', title: t('pipeNo'), width: 120, sort: true, filter: true },
        { field: 'originalLength', title: t('originalLength'), width: 130, sort: true, filter: true },
        { field: 'remainingLength', title: t('remainingMeters'), width: 130, sort: true, filter: true },
        {
          field: 'cutSegments',
          title: t('cuttingLength'),
          width: cuttingChartColumnWidth(),
          minWidth: 620,
          customRender: cuttingSegmentElements,
        },
      ],
      plugins: [filterPlugin],
      widthMode: 'standard',
      heightMode: 'standard',
      defaultRowHeight: 46,
      defaultHeaderRowHeight: 38,
      autoWrapText: false,
      tooltip: {
        isShowOverflowTextTooltip: true,
      },
      theme: {
        ...theme,
        frameStyle: {
          ...theme.frameStyle,
          borderLineWidth: [1, 0, 1, 0],
          cornerRadius: 6,
        },
        columnResize: {
          visibleOnHover: false,
        },
      },
    }
  }

  function handleCuttingCellMouseMove(event) {
    const col = event?.col
    const row = event?.row
    const cuttingColumn = 5
    if (col !== cuttingColumn || typeof row !== 'number' || row < 1) {
      hideCuttingTooltip()
      return
    }

    const hitData = cuttingSegmentHitBoxes.get(`${col}:${row}`)
    const nativeEvent = event?.event || event?.nativeEvent || event
    const tableRect = cuttingVTable?.getElement?.()?.getBoundingClientRect?.()
    const rect = tableRect || cuttingTableContainer.value?.getBoundingClientRect()
    if (!hitData || !nativeEvent || !rect) {
      hideCuttingTooltip()
      return
    }

    const localX = nativeEvent.clientX - rect.left
    let cellLeft = 0
    for (let index = 0; index < cuttingColumn; index += 1) {
      cellLeft += Number(cuttingVTable?.getColWidth?.(index)) || 0
    }
    const cellX = localX - cellLeft
    const hit = hitData.boxes.find((box) => cellX >= box.x1 && cellX <= box.x2)
    if (!hit) {
      hideCuttingTooltip()
      return
    }

    showCuttingTooltip(nativeEvent, hit.segment, hitData.pipe)
  }

  async function renderCuttingVTable() {
    await nextTick()
    if (!showCuttingChart.value || !cuttingTableContainer.value || !cuttingData.value.rows.length) {
      releaseCuttingVTable()
      return
    }

    if (cuttingVTable) {
      await cuttingVTable.updateOption(cuttingVTableOptions(), {
        clearColWidthCache: true,
        clearRowHeightCache: true,
      })
      return
    }
    const selectionLayout = createVTableSelectionLayout(cuttingTableContainer.value)
    cuttingVTable = new VTable.ListTable(selectionLayout.viewport, cuttingVTableOptions())
    releaseCuttingSelectionCount = attachVTableColumnSelectionCount(cuttingVTable, selectionLayout)
    cuttingVTable.on(VTable.ListTable.EVENT_TYPE.MOUSEMOVE_CELL, handleCuttingCellMouseMove)
    cuttingVTable.on(VTable.ListTable.EVENT_TYPE.MOUSELEAVE_CELL, hideCuttingTooltip)
    cuttingVTable.on(VTable.ListTable.EVENT_TYPE.MOUSELEAVE_TABLE, hideCuttingTooltip)
  }

  async function setCuttingTableContainer(element) {
    cuttingTableContainer.value = element
    if (!element) {
      releaseCuttingVTable()
      if (resizeObserver) {
        resizeObserver.disconnect()
        resizeObserver = null
      }
      return
    }
    if (element) {
      await renderCuttingVTable()
      setupCuttingResizeObserver()
    }
  }

  function setupCuttingResizeObserver() {
    if (!showCuttingChart.value || resizeObserver || !cuttingTableContainer.value) return
    resizeObserver = new ResizeObserver(() => {
      if (cuttingVTable) {
        cuttingVTable.updateOption(cuttingVTableOptions(), {
          clearColWidthCache: true,
          clearRowHeightCache: true,
        })
      }
    })
    resizeObserver.observe(cuttingTableContainer.value)
  }

  watch(vTableThemeKey, async () => {
    if (cuttingVTable) {
      await cuttingVTable.updateOption(cuttingVTableOptions(), {
        clearColWidthCache: true,
        clearRowHeightCache: true,
      })
    }
  })

  onBeforeUnmount(() => {
    releaseCuttingVTable()
    resizeObserver?.disconnect()
  })

  return { cuttingTooltip, formatLength, releaseCuttingVTable, renderCuttingVTable, setupCuttingResizeObserver, setCuttingTableContainer }
}
