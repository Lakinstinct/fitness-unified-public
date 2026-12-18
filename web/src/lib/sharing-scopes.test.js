import { describe, it, expect } from 'vitest'
import * as web from './sharing-scopes.js'
import { existsSync } from 'node:fs'

// ../../../api/trainers/scopes.js is openGym's server module, which is not in this repository. Loaded only when it
// is there, through a variable so the bundler does not resolve the absent path; the cases
// that compare against the server skip with that reason, the page's own cases run.
const SERVER_MOD = '../../../api/trainers/scopes.js'
const HAS_SCOPES = existsSync(new URL(SERVER_MOD, import.meta.url))
const api = HAS_SCOPES ? await import(SERVER_MOD) : {}

// Code that exists twice on purpose (CLAUDE.md): the app's copy of the scope catalog must give
// the same answers as the server's, or the consent screen would offer levels the server refuses.
describe('sharing-scopes parity with api/trainers/scopes.js', () => {
  it.skipIf(!HAS_SCOPES)('has the same constants', () => {
    for (const k of ['LEVELS', 'CATEGORIES', 'CATEGORY_IDS', 'TRAINER_DEFAULTS', 'LEAD_MODES']) expect(web[k], k).toEqual(api[k])
  })
  it.skipIf(!HAS_SCOPES)('cleans and derives the same way', () => {
    const inputs = [{}, { workouts: 'apply', photos: 'apply', evil: 'x' }, web.TRAINER_DEFAULTS, { plans: 'suggest', notes: 'view' }, null]
    for (const a of inputs) {
      for (const cap of ['view', 'apply']) expect(web.cleanScopes(a, cap)).toEqual(api.cleanScopes(a, cap))
      for (const mode of web.LEAD_MODES) for (const b of inputs) expect(web.leadScopes(mode, a, b)).toEqual(api.leadScopes(mode, a, b))
      expect(web.sharesNothing(a)).toBe(api.sharesNothing(a))
    }
    expect(web.leadModeOf('x')).toBe(api.leadModeOf('x'))
  })
})
