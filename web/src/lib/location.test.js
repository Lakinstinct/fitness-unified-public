// @vitest-environment happy-dom
// Where a fix can come from, and what each refusal means: the phone's switch, the app's
// permission, or a browser that has neither to report.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const native = vi.hoisted(() => ({ plugin: null }))
vi.mock('./cardio.js', () => ({ recorder: async () => native.plugin }))

import {
  LOCATION_DENIED,
  LOCATION_OFF,
  LOCATION_OK,
  LOCATION_UNSUPPORTED,
  locationCopy,
  locationStatus,
  openLocationSettings,
} from './location.js'

const geo = { getCurrentPosition: null }

beforeEach(() => {
  native.plugin = null
  geo.getCurrentPosition = vi.fn((ok) => ok({ coords: {} }))
  Object.defineProperty(navigator, 'geolocation', { value: geo, configurable: true })
})
afterEach(() => {
  delete navigator.geolocation
  Object.defineProperty(navigator, 'permissions', { value: undefined, configurable: true })
})

describe('on the phone', () => {
  it('says the switch is off when the system says so', async () => {
    native.plugin = { locationState: async () => ({ enabled: false, gpsEnabled: true, networkEnabled: true, permission: 'granted', precise: true }) }
    const answer = await locationStatus()
    expect(answer.state).toBe(LOCATION_OFF)
    expect(answer.native).toBe(true)
  })

  it('tells a refused permission apart from a switched-off phone', async () => {
    native.plugin = { locationState: async () => ({ enabled: true, gpsEnabled: true, networkEnabled: true, permission: 'denied', precise: true }) }
    expect((await locationStatus()).state).toBe(LOCATION_DENIED)
  })

  it('a phone with no GPS at all is unsupported, not off', async () => {
    native.plugin = { locationState: async () => ({ enabled: true, gpsEnabled: false, networkEnabled: false, permission: 'granted', precise: false }) }
    expect((await locationStatus()).state).toBe(LOCATION_UNSUPPORTED)
  })

  it('opens the phone’s location screen, and says so when it cannot', async () => {
    const calls = []
    native.plugin = {
      locationState: async () => ({ enabled: false, gpsEnabled: true, networkEnabled: true, permission: 'granted', precise: true }),
      openLocationSettings: async () => calls.push('system'),
    }
    expect(await openLocationSettings()).toBe(true)
    expect(calls).toEqual(['system'])
    native.plugin = null
    expect(await openLocationSettings()).toBe(false)
  })
})

describe('in a browser', () => {
  it('a granted permission and a fix is ok', async () => {
    Object.defineProperty(navigator, 'permissions', {
      value: { query: async () => ({ state: 'granted' }) },
      configurable: true,
    })
    const answer = await locationStatus()
    expect(answer.state).toBe(LOCATION_OK)
    expect(answer.native).toBe(false)
  })

  it('a refused permission is refused, without asking for a fix', async () => {
    Object.defineProperty(navigator, 'permissions', {
      value: { query: async () => ({ state: 'denied' }) },
      configurable: true,
    })
    expect((await locationStatus()).state).toBe(LOCATION_DENIED)
    expect(geo.getCurrentPosition).not.toHaveBeenCalled()
  })

  it('a fix the device refuses reads as location off, which is all a browser can know', async () => {
    geo.getCurrentPosition = vi.fn((ok, fail) => fail({ code: 2, message: 'unavailable' }))
    expect((await locationStatus()).state).toBe(LOCATION_OFF)
  })

  it('a refusal from the browser itself is a refusal', async () => {
    geo.getCurrentPosition = vi.fn((ok, fail) => fail({ code: 1, message: 'denied' }))
    expect((await locationStatus()).state).toBe(LOCATION_DENIED)
  })

  it('no location service at all is unsupported', async () => {
    delete navigator.geolocation
    expect((await locationStatus()).state).toBe(LOCATION_UNSUPPORTED)
  })
})

describe('the words', () => {
  it('every state has a title and something to say, and only unsupported has no way out', () => {
    for (const state of [LOCATION_OFF, LOCATION_DENIED, LOCATION_UNSUPPORTED]) {
      const copy = locationCopy(state, { native: true })
      expect(copy.title).toBeTruthy()
      expect(copy.text).toBeTruthy()
    }
    expect(locationCopy(LOCATION_UNSUPPORTED).action).toBeNull()
    expect(locationCopy(LOCATION_OFF, { native: true }).action).toBe('Turn on location')
    expect(locationCopy(LOCATION_DENIED, { native: false }).action).toBe('Try again')
  })
})
