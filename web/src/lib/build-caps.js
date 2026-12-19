// What this build of the app can do at all, as opposed to what a person switched on (Modules).
//
// openGym Offline (the Android flavour "offline", app/build.gradle) has no INTERNET permission:
// Android refuses every connection it would try. So the page does not offer what would need one:
// no server to connect or sync with (and so no sign-in, OIDC, trainer, API tokens or MCP, no
// community library, no webhooks, Strava or calendar feed), no Coach, no WebDAV backup, no
// "Watch on YouTube", no update check, no Hevy import, no gym search or map tiles. Everything that
// works on the phone alone stays: logging, plans, stats, backups to a file, Health Connect, the
// reminders, widgets, the gym reminder from where you stand.
//
// The flag is set once at start (lib/channel.js initBuildCaps, before the first render in
// main.jsx) and never changes while the app runs. Pure on purpose: no imports but modules.js, so
// any helper can ask without a cycle.
import { setUnavailableModules } from './modules.js'

// The modules that are nothing but network: off and out of Settings → Modules in this build.
export const OFFLINE_OFF_MODULES = ['coach', 'integrations', 'community']
// The Integrations cards (lib/integrations.js) that would need the network.
// opennutrition: the sister-app link (lib/sister-nutrition.js, gm-hooks) talks to another server.
export const OFFLINE_OFF_CARDS = ['hevy', 'strava', 'webdav', 'calendar', 'webhook', 'coach', 'mcp', 'opennutrition']

// The modules this server does not implement at all. The merge serves no /api/integrations* and no
// /api/watch* routes, so those switches, cards and Settings rows would open screens whose every
// control answers 404. They are marked unavailable instead, the same way the offline build marks
// what it cannot do, which hides them everywhere and takes them out of Settings → Modules.
// This belongs in a capability list the server publishes (/api/config); until it does, it is here,
// and docs/WIRING.md says so.
export const SERVER_MISSING_MODULES = ['integrations', 'watch']

// Things that are not modules: a single control whose server half does not exist here. Pairing a
// second device needs /api/account/device-link and /api/device-link/{options,verify}, which this
// server does not serve, so the sign-in screen's "Use a code from your other device" and
// Settings -> Account -> "Add another device" are not drawn. The list comes from the server's own
// GET /api/config `features` (see below), so a server that does serve them brings them back.
export const SERVER_MISSING_FEATURES = ['pairing']

let missingFeatures = new Set(SERVER_MISSING_FEATURES)

/** Whether a single control whose server half is needed may be offered. */
export function featureBuilt(id) {
  return !missingFeatures.has(id)
}

/**
 * Take the server's answer: GET /api/config `features` maps a capability to whether this server
 * serves it. Absent keys keep the build's own default, so an older server cannot unhide anything.
 */
export function setServerFeatures(features) {
  if (!features || typeof features !== 'object') return
  const next = new Set(SERVER_MISSING_FEATURES)
  for (const [id, served] of Object.entries(features)) {
    if (served) next.delete(id)
    else next.add(id)
  }
  missingFeatures = next
  subs.forEach(fn => { try { fn() } catch { /* a listener's own trouble */ } })
}

let offline = false
let serverMissing = []
const subs = new Set()

/** Whether this is openGym Offline, the build without the INTERNET permission. */
export const offlineBuild = () => offline

/** Whether something that needs the network may be offered in this build. */
export const networkBuilt = () => !offline

export function setOfflineBuild(v) {
  v = !!v
  if (v === offline) return
  offline = v
  applyUnavailable()
  subs.forEach(fn => { try { fn() } catch { /* a listener's own trouble */ } })
}

/** Mark the modules this server cannot serve as unavailable, on top of the build's own limits. */
export function setServerMissingModules(ids) {
  serverMissing = Array.isArray(ids) ? ids : []
  applyUnavailable()
}

function applyUnavailable() {
  setUnavailableModules([...(offline ? OFFLINE_OFF_MODULES : []), ...serverMissing])
}

export function subscribeBuildCaps(fn) {
  subs.add(fn)
  return () => subs.delete(fn)
}
