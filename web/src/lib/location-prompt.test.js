// @vitest-environment happy-dom
// The popup at start: when it appears, what its one button does, and that browsing never sees it.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ sheet: null, opened: [], asked: 0, next: null }))
vi.mock('../sheets.jsx', () => ({ confirmSheet: opts => { mocks.sheet = opts } }))
vi.mock('./location.js', async orig => ({
  ...(await orig()),
  openBlockerSettings: async blocker => { mocks.opened.push(blocker); return true },
  requestLocationPermission: async () => { mocks.asked += 1; return null },
}))

import { ensureReady } from './location-prompt.js'

const ready = { ready: true, blockers: [], native: true }
const off = { ready: false, blockers: ['location_off'], native: true, locationEnabled: false, precise: true, permission: 'granted', bluetoothEnabled: true }
const sensors = { ready: false, blockers: ['bluetooth_off'], native: true, locationEnabled: true, precise: true, permission: 'granted', bluetoothEnabled: false }

beforeEach(() => {
  mocks.sheet = null
  mocks.opened = []
  mocks.asked = 0
})

describe('when the start can go ahead', () => {
  it('asks nothing and shows nothing', async () => {
    const answer = await ensureReady({ readiness: async () => ready })
    expect(answer.ok).toBe(true)
    expect(answer.prompted).toBe(false)
    expect(mocks.sheet).toBeNull()
  })
})

describe('when something is missing', () => {
  it('shows one popup naming the blocker, whose button opens that setting', async () => {
    const promise = ensureReady({ readiness: async () => off })
    await Promise.resolve()
    await Promise.resolve()
    expect(mocks.sheet.title).toBe('Location is off')
    expect(mocks.sheet.confirmText).toBe('Turn on location')
    mocks.sheet.onConfirm()
    const answer = await promise
    expect(mocks.opened).toEqual(['location_off'])
    // Still off while he is in the settings screen: the screen remembers the start instead.
    expect(answer.ok).toBe(false)
    expect(answer.prompted).toBe(true)
  })

  it('names Bluetooth for a sensor, not location', async () => {
    const promise = ensureReady({ sensors: ['power'], readiness: async () => sensors })
    await Promise.resolve()
    await Promise.resolve()
    expect(mocks.sheet.title).toBe('Bluetooth is off')
    mocks.sheet.onConfirm()
    expect((await promise).blocker).toBe('bluetooth_off')
    expect(mocks.opened).toEqual(['bluetooth_off'])
  })

  it('a browser asks by asking, and opens no phone screen', async () => {
    const promise = ensureReady({ readiness: async () => ({ ...off, native: false }) })
    await Promise.resolve()
    await Promise.resolve()
    mocks.sheet.onConfirm()
    const answer = await promise
    expect(mocks.asked).toBe(1)
    expect(mocks.opened).toEqual([])
    expect(answer.prompted).toBe(true)
  })

  it('Not now cancels the start and changes nothing', async () => {
    const promise = ensureReady({ readiness: async () => off })
    await Promise.resolve()
    await Promise.resolve()
    mocks.sheet.onCancel()
    const answer = await promise
    expect(answer.ok).toBe(false)
    expect(answer.prompted).toBe(true)
    expect(mocks.opened).toEqual([])
    expect(mocks.asked).toBe(0)
  })
})

describe('the quiet check', () => {
  it('never shows a popup', async () => {
    const answer = await ensureReady({ readiness: async () => off, interactive: false })
    expect(answer.ok).toBe(false)
    expect(answer.prompted).toBe(false)
    expect(mocks.sheet).toBeNull()
  })
})
