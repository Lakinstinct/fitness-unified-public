// What a start needs, and what the one popup says when something is missing.
//
// The Android shell (v2.13) answers it in a single call, at the moment a person taps start:
//
//   startReadiness({ sensors: ['power', 'cadence', 'hr'] })
//     -> { ready, blockers: ['location_off' | 'location_imprecise' | 'bluetooth_off'],
//          locationEnabled, precise, permission, bluetoothEnabled, needsSensors }
//
// Location is needed for every activity; precise accuracy for a track worth keeping; Bluetooth
// only when a sensor is actually bound, so a plain walk is never nagged about Bluetooth. The
// shell also emits `resumed` with the same object whenever the app comes back to the front,
// which is what lets the page run the start it remembered.
//
// In a browser there is no shell: the same shape is built from the Permissions API and one
// probe, and a browser cannot see the device switch at all - it only learns that a fix failed.
// Nothing here runs while a page is being read; a screen calls it when it is about to need it.
import { t } from './i18n.js'
import { recorder } from './cardio.js'

export const LOCATION_OFF = 'location_off'
export const LOCATION_IMPRECISE = 'location_imprecise'
export const BLUETOOTH_OFF = 'bluetooth_off'

const SENSORS = new Set(['power', 'cadence', 'hr'])

async function plugin() {
  try {
    return await recorder()
  } catch {
    return null
  }
}

/** The shell's answer, or the browser's best equivalent. Never throws. */
export async function startReadiness({ sensors = [] } = {}) {
  const wanted = (Array.isArray(sensors) ? sensors : []).filter(one => SENSORS.has(one))
  const native = await plugin()
  if (native && !native.startReadiness) {
    // A build older than v2.13: it answers locationState()/check() but not readiness.
    return legacyReadiness(native, wanted)
  }
  if (native?.startReadiness) {
    try {
      const answer = await native.startReadiness({ sensors: wanted })
      return {
        native: true,
        ready: answer?.ready === true,
        blockers: Array.isArray(answer?.blockers) ? answer.blockers.filter(Boolean) : [],
        locationEnabled: answer?.locationEnabled !== false,
        precise: answer?.precise === true,
        permission: answer?.permission || 'prompt',
        bluetoothEnabled: answer?.bluetoothEnabled !== false,
        needsSensors: answer?.needsSensors === true || wanted.length > 0,
      }
    } catch {
      // An older shell: fall back to what it does answer, so a build before v2.13 still works.
      return legacyReadiness(native, wanted)
    }
  }
  return browserReadiness(wanted)
}

/** A build older than v2.13: locationState() or the check() snapshot, and nothing about Bluetooth. */
async function legacyReadiness(native, wanted) {
  let answer = null
  try {
    answer = native.locationState ? await native.locationState() : await native.check()
  } catch {
    answer = null
  }
  const enabled = answer?.enabled !== undefined ? answer.enabled !== false : answer?.locationEnabled !== false
  const gps = answer?.gpsEnabled !== undefined ? answer.gpsEnabled !== false : answer?.gps !== false
  const blockers = []
  if (!gps) blockers.push(LOCATION_OFF)
  else if (!enabled) blockers.push(LOCATION_OFF)
  return {
    native: true,
    ready: blockers.length === 0,
    blockers,
    locationEnabled: enabled,
    precise: answer?.precise === true,
    permission: answer?.permission || 'prompt',
    bluetoothEnabled: true,
    needsSensors: wanted.length > 0,
  }
}

async function browserReadiness(wanted) {
  const geo = typeof navigator !== 'undefined' ? navigator.geolocation : null
  if (!geo) {
    return { native: false, ready: false, blockers: [LOCATION_OFF], locationEnabled: false, precise: false, permission: 'unknown', bluetoothEnabled: false, needsSensors: wanted.length > 0 }
  }
  let permission = 'prompt'
  try {
    permission = (await navigator.permissions?.query({ name: 'geolocation' }))?.state || 'prompt'
  } catch {
    /* Safari has no Permissions API for geolocation: the probe decides */
  }
  if (permission === 'denied') {
    return { native: false, ready: false, blockers: [LOCATION_OFF], locationEnabled: false, precise: false, permission, bluetoothEnabled: false, needsSensors: wanted.length > 0 }
  }
  const fix = await probe(geo)
  const blockers = fix === 'ok' ? [] : [LOCATION_OFF]
  return {
    native: false,
    ready: blockers.length === 0,
    blockers,
    locationEnabled: fix === 'ok',
    precise: false, // a browser does not say; the track is whatever the device gives
    permission: fix === 'ok' ? 'granted' : permission,
    bluetoothEnabled: false,
    needsSensors: wanted.length > 0,
  }
}

function probe(geo, timeout = 8000) {
  return new Promise(resolve => {
    let settled = false
    const done = value => {
      if (settled) return
      settled = true
      resolve(value)
    }
    const timer = setTimeout(() => done('timeout'), timeout)
    try {
      geo.getCurrentPosition(
        () => {
          clearTimeout(timer)
          done('ok')
        },
        problem => {
          clearTimeout(timer)
          if (problem?.code === 1 || problem?.code === 2) done('off')
          else done('timeout')
        },
        { maximumAge: 60000, timeout, enableHighAccuracy: false },
      )
    } catch {
      clearTimeout(timer)
      done('timeout')
    }
  })
}

/** The words for one blocker, and the button that goes to the matching setting. */
export function blockerCopy(blocker, { native = false } = {}) {
  switch (blocker) {
    case LOCATION_OFF:
      return {
        title: t('Location is off'),
        text: native
          ? t('Your phone’s location is switched off, so this activity cannot be tracked. Turn it on and start again.')
          : t('This device is not giving a location, so this activity cannot be tracked. Turn location on and start again.'),
        action: native ? t('Turn on location') : t('Try again'),
      }
    case LOCATION_IMPRECISE:
      return {
        title: t('Location is not precise'),
        text: t('This app may only use an approximate location, which makes a wobbly track. Allow precise location for it in the app’s settings, then start again.'),
        action: t('Open settings'),
      }
    case BLUETOOTH_OFF:
      return {
        title: t('Bluetooth is off'),
        text: t('The sensor you picked talks over Bluetooth. Turn Bluetooth on, then start again.'),
        action: t('Turn on Bluetooth'),
      }
    default:
      return { title: t('Not ready'), text: '', action: null }
  }
}

/** Opens the screen where the missing switch lives. Returns false when nothing opened. */
export async function openBlockerSettings(blocker) {
  const native = await plugin()
  if (!native) return false
  try {
    if (blocker === BLUETOOTH_OFF && native.openBluetoothSettings) {
      await native.openBluetoothSettings()
      return true
    }
    if (native.openLocationSettings) {
      await native.openLocationSettings()
      return true
    }
    if (native.openAppSettings) {
      await native.openAppSettings()
      return true
    }
    return false
  } catch {
    return false
  }
}

/** Asks the system for the app's location permission (the phone's switch is the person's). */
export async function requestLocationPermission() {
  const native = await plugin()
  if (native?.requestPermission) {
    try {
      await native.requestPermission()
    } catch {
      /* refused, or nothing to ask */
    }
    return startReadiness()
  }
  return browserReadiness([])
}

/**
 * The shell's `resumed` event: the app came back to the front, carrying the same readiness
 * object. Returns a function that stops listening.
 */
export async function onResumed(handler) {
  const native = await plugin()
  if (!native?.addListener) return () => {}
  try {
    const handle = await native.addListener('resumed', answer => {
      handler({
        native: true,
        ready: answer?.ready === true,
        blockers: Array.isArray(answer?.blockers) ? answer.blockers.filter(Boolean) : [],
        locationEnabled: answer?.locationEnabled !== false,
        precise: answer?.precise === true,
        permission: answer?.permission || 'prompt',
        bluetoothEnabled: answer?.bluetoothEnabled !== false,
        needsSensors: answer?.needsSensors === true,
      })
    })
    return () => {
      try {
        handle?.remove?.()
      } catch {
        /* already gone */
      }
    }
  } catch {
    return () => {}
  }
}
