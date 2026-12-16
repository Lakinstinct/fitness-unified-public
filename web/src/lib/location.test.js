// @vitest-environment happy-dom
// What a start needs: the shell's readiness answer, the browser's best equivalent, and the
// words for each blocker.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const native = vi.hoisted(() => ({ plugin: null }))
vi.mock('./cardio.js', () => ({ recorder: async () => native.plugin }))

import {
  BLUETOOTH_OFF,
  LOCATION_IMPRECISE,
  LOCATION_OFF,
  blockerCopy,
  onResumed,
  openBlockerSettings,
  startReadiness,
} from './location.js'

const geo = { getCurrentPosition: null }

beforeEach(() => {
  native.plugin = null
  geo.getCurrentPosition = vi.fn(ok => ok({ coords: {} }))
  Object.defineProperty(navigator, 'geolocation', { value: geo, configurable: true })
})
afterEach(() => {
  delete navigator.geolocation
  Object.defineProperty(navigator, 'permissions', { value: undefined, configurable: true })
})

describe('on the phone', () => {
  it('ready when nothing is missing', async () => {
    native.plugin = { startReadiness: async () => ({ ready: true, blockers: [], locationEnabled: true, precise: true, permission: 'granted', bluetoothEnabled: true, needsSensors: false }) }
    const answer = await startReadiness()
    expect(answer.ready).toBe(true)
    expect(answer.native).toBe(true)
  })

  it('names the switch being off, and only that', async () => {
    native.plugin = { startReadiness: async () => ({ ready: false, blockers: ['location_off'], locationEnabled: false, precise: false, permission: 'granted', bluetoothEnabled: true }) }
    expect((await startReadiness()).blockers).toEqual([LOCATION_OFF])
  })

  it('asks for Bluetooth only when a sensor is named', async () => {
    const calls = []
    native.plugin = {
      startReadiness: async ({ sensors }) => {
        calls.push(sensors)
        return { ready: sensors.length === 0, blockers: sensors.length ? ['bluetooth_off'] : [], locationEnabled: true, precise: true, permission: 'granted', bluetoothEnabled: false, needsSensors: sensors.length > 0 }
      },
    }
    expect((await startReadiness()).ready).toBe(true)
    expect((await startReadiness({ sensors: ['power', 'nonsense'] })).blockers).toEqual([BLUETOOTH_OFF])
    expect(calls).toEqual([[], ['power']])
  })

  it('an older shell still answers, through its locationState', async () => {
    native.plugin = { locationState: async () => ({ enabled: false, gpsEnabled: true, permission: 'granted' }) }
    const answer = await startReadiness()
    expect(answer.ready).toBe(false)
    expect(answer.blockers).toEqual([LOCATION_OFF])
  })

  it('opens the setting that matches the blocker', async () => {
    const calls = []
    native.plugin = { openLocationSettings: async () => calls.push('location'), openBluetoothSettings: async () => calls.push('bluetooth') }
    expect(await openBlockerSettings(LOCATION_OFF)).toBe(true)
    expect(await openBlockerSettings(BLUETOOTH_OFF)).toBe(true)
    expect(calls).toEqual(['location', 'bluetooth'])
    native.plugin = null
    expect(await openBlockerSettings(LOCATION_OFF)).toBe(false)
  })

  it('listens for the app coming back, and stops when asked', async () => {
    let handler = null
    const remove = vi.fn()
    native.plugin = { addListener: async (event, fn) => { handler = fn; return { remove } } }
    const stop = await onResumed(answer => { handler = answer })
    const seen = handler
    seen({ ready: true, blockers: [], locationEnabled: true, precise: true })
    expect(typeof stop).toBe('function')
    stop()
    expect(remove).toHaveBeenCalled()
  })
})

describe('in a browser', () => {
  it('ready when a fix arrives', async () => {
    Object.defineProperty(navigator, 'permissions', { value: { query: async () => ({ state: 'granted' }) }, configurable: true })
    expect((await startReadiness()).ready).toBe(true)
  })

  it('not ready when the device refuses a fix, which is all a browser can know', async () => {
    geo.getCurrentPosition = vi.fn((ok, fail) => fail({ code: 2 }))
    const answer = await startReadiness()
    expect(answer.ready).toBe(false)
    expect(answer.blockers).toEqual([LOCATION_OFF])
  })

  it('not ready without a location service at all', async () => {
    delete navigator.geolocation
    expect((await startReadiness()).ready).toBe(false)
  })
})

describe('the words', () => {
  it('each blocker has a title, something to say and one button', () => {
    for (const blocker of [LOCATION_OFF, LOCATION_IMPRECISE, BLUETOOTH_OFF]) {
      const copy = blockerCopy(blocker, { native: true })
      expect(copy.title).toBeTruthy()
      expect(copy.text).toBeTruthy()
      expect(copy.action).toBeTruthy()
    }
    expect(blockerCopy(LOCATION_OFF, { native: true }).action).toBe('Turn on location')
    expect(blockerCopy(BLUETOOTH_OFF, { native: true }).action).toBe('Turn on Bluetooth')
  })
})
