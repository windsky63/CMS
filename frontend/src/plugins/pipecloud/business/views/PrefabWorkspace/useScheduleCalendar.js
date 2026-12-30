import { computed } from 'vue'

export function formatDateForInput(value) {
  if (!value) return ''
  if (value instanceof Date && !Number.isNaN(value.getTime())) {
    const year = value.getFullYear()
    const month = String(value.getMonth() + 1).padStart(2, '0')
    const day = String(value.getDate()).padStart(2, '0')
    return `${year}-${month}-${day}`
  }
  const text = String(value).trim()
  const match = text.match(/^(\d{4})-?(\d{2})-?(\d{2})/)
  if (match) {
    return `${match[1]}-${match[2]}-${match[3]}`
  }
  const parsed = new Date(text)
  if (!Number.isNaN(parsed.getTime())) {
    return formatDateForInput(parsed)
  }
  return ''
}

function dateFromInput(value) {
  const text = formatDateForInput(value)
  if (!text) return null
  const [year, month, day] = text.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  return Number.isNaN(date.getTime()) ? null : date
}

export function isWeekendDate(value) {
  const date = dateFromInput(value)
  if (!date) return false
  return date.getDay() === 0 || date.getDay() === 6
}

export function weekendDatesBetween(startValue, endValue) {
  const startDate = dateFromInput(startValue)
  const endDate = dateFromInput(endValue)
  if (!startDate || !endDate) return []

  const dates = []
  const cursor = new Date(startDate)
  while (cursor <= endDate) {
    const text = formatDateForInput(cursor)
    if (isWeekendDate(text)) {
      dates.push(text)
    }
    cursor.setDate(cursor.getDate() + 1)
  }
  return dates
}

export function parseDateList(value) {
  const seen = new Set()
  return String(value || '')
    .replace(/，|；|;/g, ',')
    .split(',')
    .map(formatDateForInput)
    .filter((date) => {
      if (!date || seen.has(date)) return false
      seen.add(date)
      return true
    })
}


export function useScheduleCalendar(config, weekends, { welding = false } = {}) {
  const dates = key => computed(() => parseDateList(config.value[key]))
  const manual = dates('manualWeldDates')
  const holidays = dates('holidayDates')
  const canceled = dates('canceledWeekendDates')
  const calendar = computed(() => {
    if (!config.value.skipHolidays) return []
    const excluded = new Set(canceled.value)
    return [...new Set([...weekends.value.filter(date => !excluded.has(date)), ...holidays.value])].sort()
  })

  function set(key, values) {
    config.value[key] = values.join(', ')
  }
  function updateStart(value) {
    const date = formatDateForInput(value)
    config.value.weldStartDate = date
    if (welding) config.value.weldDate = date
  }
  function updateManual(value) {
    set('manualWeldDates', Array.isArray(value)
      ? [...new Set(value.map(formatDateForInput).filter(Boolean))].sort() : parseDateList(value))
  }
  function updateHolidays(value) {
    const selected = new Set(Array.isArray(value) ? value.map(formatDateForInput).filter(Boolean) : parseDateList(value))
    set('holidayDates', [...selected].filter(date => !isWeekendDate(date)).sort())
    set('canceledWeekendDates', weekends.value.filter(date => !selected.has(date)))
  }
  function sync() {
    const enabled = config.value.skipHolidays
    set('holidayDates', enabled ? holidays.value.filter(date => !isWeekendDate(date)).sort() : [])
    set('canceledWeekendDates', enabled ? canceled.value.filter(isWeekendDate).sort() : [])
  }
  function applyDefaults(defaults = {}) {
    const start = formatDateForInput(defaults.weldStartDate || defaults.weldDate)
    if (start) {
      config.value.weldStartDate ||= start
      if (welding) config.value.weldDate ||= start
    }
    for (const key of ['targetDiameter','ordersPerDay','holidayDates','canceledWeekendDates']) {
      if (defaults[key]) config.value[key] ||= defaults[key]
    }
    if (typeof defaults.skipHolidays === 'boolean') config.value.skipHolidays = defaults.skipHolidays
  }
  return { manual, holidays, canceled, calendar, set, updateStart, updateManual, updateHolidays, sync, applyDefaults }
}
