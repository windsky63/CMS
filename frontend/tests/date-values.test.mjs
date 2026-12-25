import test from 'node:test'
import assert from 'node:assert/strict'
import { dateText, parseDay, parseLocalDateTime, localDateTime } from '../src/platform/forms/dateValues.js'
test('calendar dates reject overflow and preserve local calendar days', () => {
  assert.equal(dateText('2024-02-29'),'2024-02-29')
  for(const value of ['2026-02-29','2026-02-31','2026-13-01','2026-00-10','invalid']) assert.equal(dateText(value),'')
  assert.equal(dateText('20261225'),'2026-12-25')
  assert.equal(dateText(new Date(2026,11,25,23,59)),'2026-12-25')
  assert.equal(parseDay('0025-12-25').getFullYear(),25)
})
test('local timestamps preserve seconds and milliseconds and reject rollover', () => {
  const value=parseLocalDateTime('2026-12-25 09:15:30.123')
  assert.equal(localDateTime(value),'2026-12-25T09:15:30.123')
  assert.equal(localDateTime(parseLocalDateTime('2026-12-25T09:15')),'2026-12-25T09:15:00.000')
  for(const value of ['2026-02-30 09:15','2026-12-25 24:01','2026-12-25 09:60','2026-12-25 09:15:60']) assert.equal(parseLocalDateTime(value),null)
})
