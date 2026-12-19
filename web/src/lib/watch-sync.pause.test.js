// @vitest-environment happy-dom
// #976: a workout paused on the phone tells the watch when, so its clock stands still; a running
// one sends nothing new, so an older watch reads the snapshot exactly as before.
import { beforeEach, expect, it } from 'vitest'
import { has, readOr, readdirOr } from './test-support/native.js'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { buildSnapshot, _resetWatchSync } from './watch-sync.ts'

const S = pausedAt => ({
  unit: 'kg', restSec: 90, routines: [], workouts: [],
  active: { id: 'w-1', name: 'Push', cur: 0, d: '2026-11-03', start: 1000, ...(pausedAt ? { pausedAt } : {}),
    entries: [{ id: '0025', target: { sets: 1, reps: 5, weight: 60, mode: 'reps' }, sets: [{ w: 60, r: 5, done: false }] }] },
})
beforeEach(() => { localStorage.clear(); _resetWatchSync() })

// No ios/ tree in this repository: the Swift source this test reads is not here.
const HAS_IOS = has(resolve('ios/App/WatchCore/Sources/WatchCore/Model.swift'))

it.skipIf(!HAS_IOS)('sends pausedAt only while paused, and the watch stands its clock on it', () => {
  expect(buildSnapshot(S(5000)).active.pausedAt).toBe(5000)
  expect('pausedAt' in buildSnapshot(S()).active).toBe(false)
  const model = readOr(resolve('ios/App/WatchCore/Sources/WatchCore/Model.swift'))
  expect(model).toMatch(/struct ActiveWorkout[\s\S]*?var pausedAt: Double\? = nil[\s\S]*?\n\}/)
  // The Metrics page beside the set (1.4.5 redesign) carries the workout clock.
  const app = readOr(resolve('ios/App/Watch/SideScreens.swift'))
  expect(app).toContain('pauseTime: store.workoutPausedAt')
})
