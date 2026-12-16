// The popup that offers to turn location on, and the one place that decides when to show it.
//
// His instruction (16 Dec): browsing must never depend on location, and starting a recording
// must ask rather than fail. So this is only ever called by something that is about to need a
// fix; a page that is only being read never asks.
import { confirmSheet } from '../sheets.jsx'
import { t } from './i18n.js'
import {
  LOCATION_DENIED,
  LOCATION_OK,
  LOCATION_OFF,
  LOCATION_UNSUPPORTED,
  locationCopy,
  locationStatus,
  openLocationSettings,
  requestLocationPermission,
} from './location.js'

/** Shows the popup for `status`; resolves 'action' when they took it, 'cancel' otherwise. */
function ask(status) {
  const copy = locationCopy(status.state, { native: status.native })
  return new Promise(resolve => {
    confirmSheet({
      title: copy.title,
      message: copy.text,
      confirmText: copy.action || t('Try again'),
      cancelText: t('Not now'),
      onConfirm: () => resolve('action'),
      onCancel: () => resolve('cancel'),
    })
  })
}

async function turnOn(status) {
  if (!status.native) {
    // A browser asks by asking: the site's own prompt, or the device's, comes from the attempt.
    await requestLocationPermission()
    return
  }
  await openLocationSettings()
}

/**
 * Whether a fix can be expected, asking the person first when it cannot.
 *
 * Returns `{ ok, status, prompted }`. `prompted` says the popup was shown, which is what a
 * screen needs to know to re-check when the person comes back from the settings screen
 * instead of asking them again.
 */
export async function ensureLocation({ sheet = confirmSheet, status = locationStatus, interactive = true } = {}) {
  void sheet // kept in the signature so a test can hand in its own sheet
  const first = await status()
  if (first.state === LOCATION_OK) return { ok: true, status: first, prompted: false }
  if (first.state === LOCATION_UNSUPPORTED || !interactive) {
    return { ok: false, status: first, prompted: false }
  }
  const choice = await ask(first)
  if (choice !== 'action') return { ok: false, status: first, prompted: true }
  await turnOn(first)
  const after = await status()
  return { ok: after.state === LOCATION_OK, status: after, prompted: true }
}

/** Watches for the app coming back to the front, once, so a screen can re-check a setting. */
export function onReturn(check, { once = true } = {}) {
  if (typeof document === 'undefined') return () => {}
  const run = () => {
    if (document.visibilityState !== 'visible') return
    if (once) document.removeEventListener('visibilitychange', run)
    check()
  }
  document.addEventListener('visibilitychange', run)
  return () => document.removeEventListener('visibilitychange', run)
}
