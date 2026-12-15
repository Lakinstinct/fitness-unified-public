// Cardio recording: the SPA half of the ActivityRecorder plugin.
//
// The native half is in mobile/ and is described in
// docs/mobile/capability-contract.md: a foreground service keeps GPS fixes
// coming with the screen off, spools every point to a JSON-lines file, and
// hands the page the points it has not drained yet. Everything here is what the
// contract says the page owes:
//
//   - turn the points into GPX 1.1, with the heart rate the service stamped on
//     each point kept as a TrackPointExtension,
//   - keep a queue of finished tracks that have not reached the server yet, and
//     retry it, because a phone leaves signal exactly when a run ends,
//   - rebuild a track from spoolFile when Android killed the process mid-run.
//
// Nothing here runs on a browser: without the plugin every call reports that
// recording needs the app, and no screen pretends otherwise.

const PLUGIN = 'ActivityRecorder'
const HR_PLUGIN = 'HeartRateSensor'
const QUEUE_DIR = 'fu-recordings'
const QUEUE_INDEX = 'fu-recordings/index.json'

let cached = null

/** The recorder plugin, or null when this is not the Android app. */
export async function recorder() {
  if (cached !== undefined && cached !== null) return cached
  try {
    const { Capacitor, registerPlugin } = await import('@capacitor/core')
    if (!Capacitor.isNativePlatform()) {
      cached = null
      return null
    }
    cached = registerPlugin(PLUGIN)
    return cached
  } catch {
    cached = null
    return null
  }
}

/** The heart-rate plugin, or null. */
export async function heartRate() {
  try {
    const { Capacitor, registerPlugin } = await import('@capacitor/core')
    if (!Capacitor.isNativePlatform()) return null
    return registerPlugin(HR_PLUGIN)
  } catch {
    return null
  }
}

/** Whether the filesystem plugin is available (the queue uses it on a phone). */
async function filesystem() {
  try {
    const { Capacitor } = await import('@capacitor/core')
    if (!Capacitor.isNativePlatform()) return null
    const { Filesystem, Directory, Encoding } = await import('@capacitor/filesystem')
    return { Filesystem, Directory, Encoding }
  } catch {
    return null
  }
}

const pad = (n, width = 2) => String(n).padStart(width, '0')

/** An ISO 8601 timestamp in UTC, which is what GPX wants. */
export function isoTime(ms) {
  const d = new Date(ms)
  return (
    `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T` +
    `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}Z`
  )
}

const escapeXml = (value) =>
  String(value).replace(/[<>&'"]/g, c => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', "'": '&apos;', '"': '&quot;' })[c])

/**
 * A GPX 1.1 document for one track.
 *
 * Points carry time, elevation, speed and heart rate when the service recorded
 * them; a point with no fix is dropped rather than written as 0,0, because a
 * (0,0) in a track draws a line across the Atlantic.
 */
export function buildGpx({ points, type = 'run', name, startedAt, hrKind = 'bpm' }) {
  const usable = (points || []).filter(
    p => Number.isFinite(Number(p?.lat)) && Number.isFinite(Number(p?.lon)) && Math.abs(Number(p.lat)) <= 90 && Math.abs(Number(p.lon)) <= 180 && !(Number(p.lat) === 0 && Number(p.lon) === 0),
  )
  if (!usable.length) return null
  const start = startedAt || usable[0].t || Date.now()
  const label = name || `${type} · ${new Date(start).toLocaleString()}`
  const body = usable
    .map(p => {
      const bits = [`      <trkpt lat="${Number(p.lat).toFixed(7)}" lon="${Number(p.lon).toFixed(7)}">`]
      if (Number.isFinite(Number(p.alt))) bits.push(`        <ele>${Number(p.alt).toFixed(2)}</ele>`)
      if (Number.isFinite(Number(p.t))) bits.push(`        <time>${isoTime(Number(p.t))}</time>`)
      const extensions = []
      if (Number.isFinite(Number(p.speed))) extensions.push(`          <gpxtpx:speed>${Number(p.speed).toFixed(3)}</gpxtpx:speed>`)
      if (Number.isFinite(Number(p.hr))) extensions.push(`          <gpxtpx:hr>${Math.round(Number(p.hr))}</gpxtpx:hr>`)
      if (extensions.length) {
        bits.push('        <extensions>', '          <gpxtpx:TrackPointExtension>', ...extensions, '          </gpxtpx:TrackPointExtension>', '        </extensions>')
      }
      bits.push('      </trkpt>')
      return bits.join('\n')
    })
    .join('\n')

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<gpx version="1.1" creator="fitness-unified" xmlns="http://www.topografix.com/GPX/1/1"',
    '     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">',
    '  <metadata>',
    `    <name>${escapeXml(label)}</name>`,
    `    <time>${isoTime(start)}</time>`,
    '  </metadata>',
    '  <trk>',
    `    <name>${escapeXml(label)}</name>`,
    `    <type>${escapeXml(type)}</type>`,
    '    <trkseg>',
    body,
    '    </trkseg>',
    '  </trk>',
    '</gpx>',
    '',
  ].join('\n')
}

/**
 * The points left in the spool file after the process died.
 *
 * The service writes one JSON object per line. A line can be half written when
 * the process is killed, so a bad line is skipped instead of losing the file.
 */
export async function readSpool(path) {
  if (!path) return []
  const fs = await filesystem()
  if (!fs) return []
  try {
    const { data } = await fs.Filesystem.readFile({ path, encoding: fs.Encoding.UTF8 })
    return String(data || '')
      .split('\n')
      .map(line => line.trim())
      .filter(Boolean)
      .map(line => {
        try {
          return JSON.parse(line)
        } catch {
          return null
        }
      })
      .filter(p => p && Number.isFinite(Number(p.lat)) && Number.isFinite(Number(p.lon)))
  } catch {
    return []
  }
}

/* ------------------------------------------------------------------ the queue */

async function readIndex() {
  const fs = await filesystem()
  if (fs) {
    try {
      const { data } = await fs.Filesystem.readFile({ path: QUEUE_INDEX, encoding: fs.Encoding.UTF8 })
      return JSON.parse(String(data || '[]'))
    } catch {
      return []
    }
  }
  try {
    return JSON.parse(localStorage.getItem(QUEUE_INDEX) || '[]')
  } catch {
    return []
  }
}

async function writeIndex(items) {
  const fs = await filesystem()
  const text = JSON.stringify(items)
  if (fs) {
    try {
      await fs.Filesystem.mkdir({ path: QUEUE_DIR, directory: fs.Directory.Data, recursive: true })
    } catch {
      /* already there */
    }
    await fs.Filesystem.writeFile({ path: QUEUE_INDEX, data: text, directory: fs.Directory.Data, encoding: fs.Encoding.UTF8 })
    return
  }
  localStorage.setItem(QUEUE_INDEX, text)
}

/** Everything recorded and not yet accepted by the server, oldest first. */
export async function listQueue() {
  const items = await readIndex()
  return items.sort((a, b) => (a.startedAt || 0) - (b.startedAt || 0))
}

/**
 * Keep a finished track until the server has it.
 *
 * The GPX goes to a file on a phone (a two-hour ride is megabytes, more than a
 * WebView's storage should hold) and to storage on the web, where recording
 * cannot happen anyway but a queued file can still be sent.
 */
export async function enqueue({ gpx, type, startedAt, distanceM, durationMs, source = 'recorder' }) {
  const id = `${startedAt || Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  const items = await readIndex()
  const fs = await filesystem()
  if (fs) {
    await fs.Filesystem.mkdir({ path: QUEUE_DIR, directory: fs.Directory.Data, recursive: true }).catch(() => {})
    await fs.Filesystem.writeFile({
      path: `${QUEUE_DIR}/${id}.gpx`,
      data: gpx,
      directory: fs.Directory.Data,
      encoding: fs.Encoding.UTF8,
    })
    items.push({ id, file: `${QUEUE_DIR}/${id}.gpx`, type, startedAt, distanceM, durationMs, source, tries: 0 })
  } else {
    items.push({ id, gpx, type, startedAt, distanceM, durationMs, source, tries: 0 })
  }
  await writeIndex(items)
  return id
}

async function readQueuedGpx(item) {
  if (item.gpx) return item.gpx
  const fs = await filesystem()
  if (!fs || !item.file) return null
  try {
    const { data } = await fs.Filesystem.readFile({ path: item.file, encoding: fs.Encoding.UTF8 })
    return String(data || '')
  } catch {
    return null
  }
}

async function dropQueued(item) {
  const items = (await readIndex()).filter(x => x.id !== item.id)
  await writeIndex(items)
  const fs = await filesystem()
  if (fs && item.file) {
    await fs.Filesystem.deleteFile({ path: item.file, directory: fs.Directory.Data }).catch(() => {})
  }
}

/**
 * Send every queued track to the server, oldest first.
 *
 * Stops at the first failure so the order is kept and a dead connection does not
 * burn through the whole queue. `onProgress(done, total)` is called after each
 * one so a screen can show it moving.
 */
export async function flushQueue({ onProgress, fetchImpl = fetch } = {}) {
  const items = await listQueue()
  let done = 0
  let failed = 0
  for (const item of items) {
    const gpx = await readQueuedGpx(item)
    if (!gpx) {
      await dropQueued(item)
      continue
    }
    const body = new FormData()
    body.append('file', new Blob([gpx], { type: 'application/gpx+xml' }), `${item.type || 'activity'}-${item.startedAt || item.id}.gpx`)
    try {
      const response = await fetchImpl('/api/v1/activities/import', {
        method: 'POST',
        body,
        credentials: 'include',
        // The same key on a retry, so a track that was accepted but whose answer
        // was lost is not imported twice.
        headers: { 'Idempotency-Key': `"${item.id}"` },
      })
      if (response.status === 202 || response.ok) {
        await dropQueued(item)
        done += 1
        onProgress?.(done, items.length)
        continue
      }
      if (response.status >= 400 && response.status < 500) {
        // The server will never take this file: keep it out of the way, not in a
        // queue that retries it for ever.
        await dropQueued(item)
        failed += 1
        continue
      }
      failed += 1
      break
    } catch {
      failed += 1
      break
    }
  }
  return { sent: done, left: (await listQueue()).length, failed }
}

/** Format a duration the way the recorder reports it: milliseconds, not seconds. */
// What the recording row says about itself. An automatic pause is the phone's
// decision, not the user's, and saying so is the difference between "the app is
// working" and "the app has stopped": moving again resumes it, and nothing is lost.
export function pauseLabel(state) {
  if (!state?.recording) return 'Idle'
  if (!state.paused) return 'Recording'
  return state.pausedBy === 'auto' ? 'Auto-paused' : 'Paused'
}

export function clockText(ms) {
  const total = Math.max(0, Math.round(Number(ms || 0) / 1000))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

/** Metres, in the unit the profile uses. */
export function distanceText(metres, unit = 'km') {
  const m = Number(metres || 0)
  if (unit === 'mi') return `${(m / 1609.344).toFixed(2)} mi`
  return m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`
}
