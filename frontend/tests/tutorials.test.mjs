import test from 'node:test'
import assert from 'node:assert/strict'
import { lessons, lessonRoute, visibleLessons } from '../src/plugins/tutorials/lessons.js'

test('tutorial links preserve the selected application and parser input route', () => {
 const idf = lessons.find(lesson => lesson.id === 'pipecloud.idf')
 assert.equal(lessonRoute(idf, 42), '/pipecloud/files/parser?tab=parse&project_id=42')
 const form = lessons.find(lesson => lesson.id === 'platform.form')
 assert.equal(lessonRoute(form, 18), '/apps/18/design')
 assert.equal(lessonRoute(lessons.find(lesson => lesson.id === 'pipecloud.initial'), 42, '/pipecloud/prefab/initialization'), '/pipecloud/prefab/initialization?project_id=42')
})

test('optional lessons follow plugin availability while platform lessons remain usable', () => {
 const core = visibleLessons([])
 assert.ok(core.length >= 7)
 assert.ok(core.every(lesson => !lesson.plugin))
 assert.ok(visibleLessons(['approval']).some(lesson => lesson.id === 'platform.approval'))
 assert.ok(!visibleLessons(['approval']).some(lesson => lesson.id.startsWith('pipecloud.')))
 assert.equal(visibleLessons(['approval','pipecloud']).length, lessons.length)
})

test('guided write steps wait for successful requests rather than reading acknowledgement', () => {
 for (const id of ['platform.application','platform.record','platform.import','platform.roles','pipecloud.arrival']) {
  const lesson = lessons.find(item => item.id === id)
  assert.ok(lesson.steps.some(step => step.request), `${id} has a successful-write check`)
 }
 for (const lesson of lessons) {
  assert.ok(lesson.route.startsWith('/') && !lesson.route.startsWith('//'))
  for (const step of lesson.steps) {
   assert.ok(step.text.length < 100)
   if (step.request) assert.doesNotThrow(() => new RegExp(step.request.path))
  }
 }
})
