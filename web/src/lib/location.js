// Is this device giving us a location, and what should the app say when it is not.
//
// Two different things stop a fix arriving, and they need two different answers:
//
//   - the phone's own location switch is off: nothing will arrive however the app is allowed;
//   - the app is not allowed to use location: the switch may well be on.
//
// The phone answers both through the recorder plugin (v2.12 of the Android shell):
// `locationState()` -> { enabled, gpsEnabled, networkEnabled, permission, precise }, and
// `openLocationSettings()`, which opens the phone's own location screen. The same three
// location fields ride on every `check()` and `state()` snapshot, so a page that is already
// polling a recording sees the switch go off without a second call. A browser answers what it
// can from the Permissions API and a probe, and is honest that it cannot see the device switch
// at all: it only learns that the request failed.
//
// The rule this module exists for: browsing never depends on location. Nothing here is called
// while a page is being read; a screen that needs a fix asks for it when it needs it, and the
// answer is a state the screen can show and act on, never an exception.
import { t } from './i18n.js'
import { recorder } from './cardio.js'

/** What a screen gets back. `ok` means a fix can be expected. */
export const LOCATION_OK = 'ok'
export const LOCATION_OFF = 'off' // the phone's switch is off
export const LOCATION_DENIED = 'denied' // this app may not use location
export const LOCATION_UNSUPPORTED = 'unsupported' // no location service at all

/** The recorder plugin on a phone, or null in a browser. */
async function nativePlugin() {
  try {
    return await recorder()
  } catch {
    return null
  }
}

/** The state out of a `locationState()` answer, or out of a check()/state() snapshot. */
function fromShell(answer) {
  if (!answer) return null
  const permission = answer.permission || 'prompt'
  // v2.12 answers `locationState()`; the same three fields ride on every snapshot, so an older
  // shell that has only `check()` still answers this, one call later.
  const enabled = answer.enabled !== undefined ? answer.enabled !== false : answer.locationEnabled !== false
  const gps = answer.gpsEnabled !== undefined ? answer.gpsEnabled !== false : answer.gps !== false
  return {
    supported: gps,
    permission,
    enabled,
    precise: answer.precise === true,
    native: true,
    state: !gps
      ? LOCATION_UNSUPPORTED
      : permission === 'denied'
        ? LOCATION_DENIED
        : !enabled
          ? LOCATION_OFF
          : LOCATION_OK,
  }
}

/** The raw answer, for a screen that wants to explain itself. */
export async function locationStatus() {
  const plugin = await nativePlugin()
  if (plugin) {
    try {
      const answer = plugin.locationState ? await plugin.locationState() : await plugin.check()
      const state = fromShell(answer)
      if (state) return state
    } catch {
      /* an old build, or the service is not up yet: the browser's answer is no use on a phone,
         so fall through and let the caller see "unknown" rather than a wrong "off" */
      return { supported: true, permission: 'unknown', enabled: null, native: true, state: LOCATION_OK }
    }
  }
  return webStatus()
}

/** What a browser can tell: the permission, and whether a fix actually arrives. */
async function webStatus() {
  const geo = typeof navigator !== 'undefined' ? navigator.geolocation : null
  if (!geo) return { supported: false, permission: 'unknown', enabled: null, native: false, state: LOCATION_UNSUPPORTED }

  let permission = 'prompt'
  try {
    const status = await navigator.permissions?.query({ name: 'geolocation' })
    permission = status?.state || 'prompt'
  } catch {
    /* Safari has no Permissions API for geolocation: the probe below decides */
  }
  if (permission === 'denied') {
    return { supported: true, permission, enabled: null, native: false, state: LOCATION_DENIED }
  }

  // A browser cannot see the device switch. A fix that fails without the person being asked
  // means the device will not give one: the closest the web can get to "location is off".
  const fix = await probe(geo)
  if (fix === 'ok') return { supported: true, permission: 'granted', enabled: true, native: false, state: LOCATION_OK }
  if (fix === 'denied') return { supported: true, permission: 'denied', enabled: null, native: false, state: LOCATION_DENIED }
  if (fix === 'off') return { supported: true, permission, enabled: false, native: false, state: LOCATION_OFF }
  return { supported: true, permission, enabled: null, native: false, state: LOCATION_OK }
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
          // 1 is PERMISSION_DENIED, which a browser also uses when the device refuses to give a
          // position at all (location switched off). 2 and 3 are "no signal" and "too slow".
          if (problem?.code === 1) done('denied')
          else if (problem?.code === 2) done('off')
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

/** Asks the system for the app's permission (the phone's switch is the person's to flip). */
export async function requestLocationPermission() {
  const plugin = await nativePlugin()
  if (plugin?.requestPermission) {
    try {
      await plugin.requestPermission()
    } catch {
      /* refused, or nothing to ask */
    }
    return locationStatus()
  }
  // In a browser, asking again is simply trying a fix: the prompt comes from the browser.
  return webStatus()
}

/** Opens the screen where the missing switch lives. Returns false when nothing opened. */
export async function openLocationSettings() {
  const plugin = await nativePlugin()
  if (!plugin?.openLocationSettings) return false
  try {
    await plugin.openLocationSettings()
    return true
  } catch {
    return false
  }
}

/** The words for a state, in one place so every screen says the same thing. */
export function locationCopy(state, { native = false } = {}) {
  switch (state) {
    case LOCATION_OFF:
      return {
        title: t('Location is off'),
        text: native
          ? t('Your phone’s location is switched off, so a run cannot be recorded. Turn it on and try again.')
          : t('This device is not giving a location. Turn location on for the browser or the device, then try again.'),
        action: native ? t('Turn on location') : t('Try again'),
      }
    case LOCATION_DENIED:
      return {
        title: t('Location is not allowed'),
        text: native
          ? t('openGym is not allowed to use your location. Allow it in the app’s settings, then try again.')
          : t('This browser is blocking location for openGym. Allow it in the site settings, then try again.'),
        action: native ? t('Open settings') : t('Try again'),
      }
    case LOCATION_UNSUPPORTED:
      return {
        title: t('No location on this device'),
        text: t('This device has no location service, so a run cannot be recorded here. Everything else works as usual.'),
        action: null,
      }
    default:
      return { title: t('Location'), text: '', action: null }
  }
}
