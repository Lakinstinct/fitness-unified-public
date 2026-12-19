// The phone app's first-start permission steps: right after "Use on this device" or a finished
// pairing, one short screen per thing the OS has to be asked about, each with one Continue that
// leads to the OS dialog (views/PermissionSteps.jsx renders them). The OS dialog alone says
// nothing about why; asked cold, mid-rest, people tap "Don't allow" and the rest timer never reaches the lock screen.
//
// A step is { id, state(), request() }. state() answers 'prompt' when there is something to
// ask, anything else ('granted', 'denied', 'unsupported') skips the step: never a screen for a
// permission already given, nor for one the OS will not show a dialog for any more. Each step is
// shown once per device, whatever the answer in the OS dialog.
//
// Health, both phones: Continue asks the OS for it and switches the app's health setting on, the same
// switch as Settings → Integrations (lib/health-sync.js). On the iPhone that is Apple Health (workouts
// and weigh-ins, the heart rate and the body weight, which the Apple Watch app goes by too); on Android
// it is Health Connect. Turning it all off in the OS sheet is the no, and Settings switches it off too.
//
// Android also gets location (the track of a run) and the camera (the gym's check-in code) on a screen
// of their own. Both ask through the same plugin calls the features themselves use, so the dialog is
// the one those features would raise later, not a second, different ask.
import { MOBILE } from './mobile.js'
import { askNotifPermissionOnce } from './rest-alert.js'
import { healthStatus, loadHealth, enableHealth } from './health-sync.js'
import { recorder } from './cardio.js'

export const SEEN_KEY = 'gym_onboard_perms_seen'

const readSeen = () => { try { return JSON.parse(localStorage.getItem(SEEN_KEY)) || [] } catch { return [] } }
export function markStepSeen(id) {
  const seen = readSeen()
  if (seen.includes(id)) return
  try { localStorage.setItem(SEEN_KEY, JSON.stringify([...seen, id])) } catch { /* shown again next first start, which is rare */ }
}

async function notificationState() {
  try {
    const { LocalNotifications } = await import('@capacitor/local-notifications')
    const p = await LocalNotifications.checkPermissions()
    return p.display === 'granted' ? 'granted' : p.display === 'denied' ? 'denied' : 'prompt'
  } catch { return 'unsupported' }
}

// 'prompt' while the iPhone app has Apple Health to offer and it is still off.
async function appleHealthState() {
  const st = await healthStatus()
  if (st.platform !== 'ios' || st.status !== 'available') return 'unsupported'
  return (await loadHealth()).on ? 'granted' : 'prompt'
}
async function appleHealthRequest() {
  const { useStore } = await import('../store/useStore.js')
  return enableHealth(useStore.getState().S)
}

// Capacitor's PermissionState, as the plugins report it. 'prompt-with-rationale' is still a prompt.
const asked = v => (v === 'granted' ? 'granted' : v === 'denied' ? 'denied' : 'prompt')

// Android, the track of a run or ride: the recorder plugin's own request, so the dialog is the one
// the record button would raise later rather than a second, different ask.
async function locationState() {
  const r = await recorder()
  if (!r) return 'unsupported'
  return asked((await r.check())?.permission)
}
async function locationRequest() {
  const r = await recorder()
  return r ? r.requestPermission().then(() => true).catch(() => false) : false
}

// Android, Health Connect: offered only where the store is installed and usable, and only while it
// is off. Continue runs the same enable the Settings switch does, so the two cannot disagree.
async function healthConnectState() {
  const st = await healthStatus()
  if (st.status !== 'available' || st.platform !== 'android') return 'unsupported'
  return st.granted ? 'granted' : 'prompt'
}
async function healthConnectRequest() {
  const { useStore } = await import('../store/useStore.js')
  return enableHealth(useStore.getState().S)
}

// Android, the camera, for the gym's check-in code.
async function cameraState() {
  try {
    const { BarcodeScanner } = await import('@capacitor-mlkit/barcode-scanning')
    return asked((await BarcodeScanner.checkPermissions()).camera)
  } catch { return 'unsupported' }
}
async function cameraRequest() {
  try {
    const { BarcodeScanner } = await import('@capacitor-mlkit/barcode-scanning')
    return (await BarcodeScanner.requestPermissions()).camera === 'granted'
  } catch { return false }
}

export const STEPS = [
  // The same request the first rest makes (rest-alert.js): it asks through LocalNotifications,
  // which is POST_NOTIFICATIONS on Android 13+ and the usual alert on iOS, and records the
  // answer so the first rest does not ask a second time.
  { id: 'notifications', state: notificationState, request: () => askNotifPermissionOnce() },
  // Android: the three asks worth a screen of their own before the first session. Steps and the
  // background location of the gym reminder are not here on purpose: ACTIVITY_RECOGNITION has no
  // state the page can read (so a screen could not skip itself when it is already granted, and the
  // record screen asks it), and Android wants background location asked where the gym reminder is
  // switched on, not at first start.
  { id: 'location', state: locationState, request: locationRequest },
  { id: 'healthConnect', state: healthConnectState, request: healthConnectRequest },
  { id: 'camera', state: cameraState, request: cameraRequest },
  { id: 'appleHealth', state: appleHealthState, request: appleHealthRequest },
]

/** The steps this device still has to see, in order. Empty off the phone app. */
export async function pendingSteps(steps = STEPS, mobile = MOBILE) {
  if (!mobile) return []
  const seen = readSeen()
  const out = []
  for (const s of steps) {
    if (seen.includes(s.id)) continue
    if ((await s.state().catch(() => 'unsupported')) === 'prompt') out.push(s)
  }
  return out
}
