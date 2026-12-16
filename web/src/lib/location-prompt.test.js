// @vitest-environment happy-dom
// The popup: when it appears, what its one button does, and that a page is never blocked by it.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ sheet: null, status: null, opened: [], asked: 0 }))
vi.mock('../sheets.jsx', () => ({ confirmSheet: opts => { mocks.sheet = opts } }))
vi.mock('./location.js', async orig => ({
  ...(await orig()),
  locationStatus: async () => mocks.status,
  openLocationSettings: async () => { mocks.opened.push('settings'); return true },
  requestLocationPermission: async () => { mocks.asked += 1; return mocks.status },
}))

import { ensureLocation } from './location-prompt.js'
import { LOCATION_DENIED, LOCATION_OFF, LOCATION_OK, LOCATION_UNSUPPORTED } from './location.js'

const off = { state: LOCATION_OFF, native: true, permission: 'granted', enabled: false }
const denied = { state: LOCATION_DENIED, native: true, permission: 'denied', enabled: true }
const ok = { state: LOCATION_OK, native: true, permission: 'granted', enabled: true }

beforeEach(() => {
  mocks.sheet = null
  mocks.opened = []
  mocks.asked = 0
})

describe('when location is fine', () => {
  it('asks nothing', async () => {
    mocks.status = ok
    const answer = await ensureLocation()
    expect(answer.ok).toBe(true)
    expect(answer.prompted).toBe(false)
    expect(mocks.sheet).toBeNull()
  })
})

describe('when it is off', () => {
  it('shows one popup with the words for the phone, and its button opens the phone’s screen', async () => {
    mocks.status = off
    const promise = ensureLocation()
    await Promise.resolve()
    await Promise.resolve()
    expect(mocks.sheet.title).toBe('Location is off')
    expect(mocks.sheet.confirmText).toBe('Turn on location')
    mocks.sheet.onConfirm()
    const answer = await promise
    expect(mocks.opened).toEqual(['settings'])
    // Still off when they come back from the screen, so the screen knows to wait, not to fail.
    expect(answer.ok).toBe(false)
    expect(answer.prompted).toBe(true)
  })

  it('a browser asks by asking, and never opens a phone screen', async () => {
    mocks.status = { state: LOCATION_OFF, native: false, permission: 'prompt', enabled: null }
    const promise = ensureLocation()
    await Promise.resolve()
    await Promise.resolve()
    mocks.sheet.onConfirm()
    const answer = await promise
    expect(mocks.asked).toBe(1)
    expect(mocks.opened).toEqual([])
    expect(answer.prompted).toBe(true)
  })

  it('Not now closes it and changes nothing', async () => {
    mocks.status = off
    const promise = ensureLocation()
    await Promise.resolve()
    await Promise.resolve()
    mocks.sheet.onCancel()
    const answer = await promise
    expect(answer.ok).toBe(false)
    expect(mocks.opened).toEqual([])
    expect(mocks.asked).toBe(0)
  })
})

describe('the cases that are not a question', () => {
  it('a refused permission is offered the settings screen too', async () => {
    mocks.status = denied
    const promise = ensureLocation()
    await Promise.resolve()
    await Promise.resolve()
    expect(mocks.sheet.title).toBe('Location is not allowed')
    mocks.sheet.onConfirm()
    expect((await promise).ok).toBe(false)
    expect(mocks.opened).toEqual(['settings'])
  })

  it('a device with no location at all is told once, with no button to press', async () => {
    mocks.status = { state: LOCATION_UNSUPPORTED, native: true, permission: 'granted', enabled: true }
    const answer = await ensureLocation()
    expect(answer.ok).toBe(false)
    expect(answer.prompted).toBe(false)
    expect(mocks.sheet).toBeNull()
  })

  it('a quiet check (a page being read) never shows a popup', async () => {
    mocks.status = off
    const answer = await ensureLocation({ interactive: false })
    expect(answer.ok).toBe(false)
    expect(mocks.sheet).toBeNull()
  })
})
