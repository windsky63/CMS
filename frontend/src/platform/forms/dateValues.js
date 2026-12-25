export const pad = (value, length = 2) => String(value).padStart(length, '0')
export function dateText(value) {
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? '' : `${pad(value.getFullYear(),4)}-${pad(value.getMonth()+1)}-${pad(value.getDate())}`
  const match = String(value || '').match(/^(\d{4})-?(\d{2})-?(\d{2})(?:$|[T ])/)
  if (!match || Number(match[1]) < 1) return ''
  const [, y, m, d] = match, date = new Date(0)
  date.setFullYear(Number(y), Number(m)-1, Number(d)); date.setHours(0,0,0,0)
  return date.getFullYear() === Number(y) && date.getMonth() === Number(m)-1 && date.getDate() === Number(d) ? `${y}-${m}-${d}` : ''
}
export function parseDay(value) {
  const text = dateText(value)
  if (!text) return null
  const [y,m,d] = text.split('-').map(Number), date = new Date(0)
  date.setFullYear(y,m-1,d); date.setHours(0,0,0,0)
  return date
}
export function localDateTime(value) {
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? '' : `${dateText(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.${pad(date.getMilliseconds(),3)}`
}
export function parseLocalDateTime(value) {
  const match = String(value || '').match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?$/)
  if (!match || !dateText(match[1])) return null
  const [,day,h,m,s='0',ms='0'] = match
  if (+h>23 || +m>59 || +s>59) return null
  const date = parseDay(day); date.setHours(+h,+m,+s,Number(ms.padEnd(3,'0')))
  return date.getHours() === +h && date.getMinutes() === +m ? date : null
}
