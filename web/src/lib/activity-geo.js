// The numbers a map screen needs from an activity's streams: kilometre or mile markers, the
// splits those markers cut the run into, the elevation profile, and what was happening at a
// point the person scrubs to.
//
// Everything here reads the stored samples and nothing else. No interpolation, no smoothing, no
// made-up values: a stream that is absent gives no markers, no profile and no reading, and the
// screen says nothing rather than drawing a flat line at zero.

const METRES_PER_MILE = 1609.344

/** The distance between two fixes, in metres (haversine, the same formula the parser uses). */
export function between(a, b) {
  const R = 6371008.8
  const toRad = d => (d * Math.PI) / 180
  const dLat = toRad(b[0] - a[0])
  const dLon = toRad(b[1] - a[1])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)))
}

/** Cumulative distance at each sample, from the stored `distance` stream or the positions. */
export function cumulative({ distance, latlng }) {
  if (Array.isArray(distance) && distance.length > 1) return distance.map(v => Number(v) || 0)
  if (!Array.isArray(latlng) || latlng.length < 2) return null
  const out = [0]
  for (let i = 1; i < latlng.length; i += 1) {
    out.push(out[i - 1] + between(latlng[i - 1], latlng[i]))
  }
  return out
}

/**
 * A marker every whole kilometre (or mile), placed at the sample where that distance is first
 * passed. The marker sits on a real fix, never on a point computed between two of them.
 */
export function unitMarkers({ latlng, distance, unit = 'km' }) {
  const cum = cumulative({ distance, latlng })
  if (!cum || !Array.isArray(latlng) || latlng.length < 2) return []
  const step = unit === 'mi' ? METRES_PER_MILE : 1000
  const out = []
  let next = step
  for (let i = 1; i < cum.length; i += 1) {
    while (next <= cum[i]) {
      out.push({ at: next, index: i, point: latlng[i], label: String(Math.round(next / step)) })
      next += step
    }
  }
  return out
}

/** One split per whole unit, plus the last part if it is long enough to mean anything. */
export function splits({ latlng, distance, time, unit = 'km' }) {
  const cum = cumulative({ distance, latlng })
  if (!cum || !Array.isArray(time) || time.length < 2) return []
  const step = unit === 'mi' ? METRES_PER_MILE : 1000
  const out = []
  let startIndex = 0
  let next = step
  for (let i = 1; i < cum.length; i += 1) {
    while (next <= cum[i]) {
      const seconds = time[i] - time[startIndex]
      if (seconds > 0) out.push({ label: String(Math.round(next / step)), metres: step, seconds, pace: seconds / (step / 1000) })
      startIndex = i
      next += step
    }
  }
  const covered = cum[cum.length - 1]
  const done = out.length * step
  const rest = covered - done
  if (rest > step * 0.1) {
    const seconds = time[time.length - 1] - time[startIndex]
    if (seconds > 0) out.push({ label: '+', metres: rest, seconds, pace: seconds / (rest / 1000) })
  }
  return out
}

/** The elevation profile as (distance, height) pairs, one per sample that has both. */
export function elevationSeries({ latlng, distance, altitude }) {
  if (!Array.isArray(altitude) || altitude.length < 2) return []
  const cum = cumulative({ distance, latlng })
  if (!cum) return []
  const out = []
  for (let i = 0; i < altitude.length && i < cum.length; i += 1) {
    const value = Number(altitude[i])
    if (!Number.isFinite(value)) continue
    out.push([cum[i], value])
  }
  return out
}

/** Total climb and descent from the stored heights, ignoring wobble under a metre. */
export function climb({ altitude }, threshold = 1) {
  if (!Array.isArray(altitude) || altitude.length < 2) return null
  let up = 0
  let down = 0
  let last = Number(altitude[0])
  for (const raw of altitude.slice(1)) {
    const value = Number(raw)
    if (!Number.isFinite(value)) continue
    const delta = value - last
    if (delta >= threshold) { up += delta; last = value }
    else if (delta <= -threshold) { down += -delta; last = value }
  }
  return { up: Math.round(up), down: Math.round(down) }
}

/**
 * What was happening at the sample nearest a distance: the nearest stored sample, reported as
 * it is stored. `null` for a stream the file did not carry.
 */
export function atDistance({ latlng, distance, time, speed, heart_rate }, metres) {
  const cum = cumulative({ distance, latlng })
  if (!cum || !cum.length) return null
  let best = 0
  let bestGap = Infinity
  for (let i = 0; i < cum.length; i += 1) {
    const gap = Math.abs(cum[i] - metres)
    if (gap < bestGap) { bestGap = gap; best = i }
  }
  const value = (series) => (Array.isArray(series) && Number.isFinite(Number(series[best])) ? Number(series[best]) : null)
  return {
    index: best,
    at: cum[best],
    point: Array.isArray(latlng) ? latlng[best] || null : null,
    speed: value(speed),
    hr: value(heart_rate),
    seconds: Array.isArray(time) && Number.isFinite(Number(time[best])) ? Number(time[best]) - Number(time[0]) : null,
  }
}


/**
 * A stored distance, in the unit the screen prints.
 *
 * A real zero is a distance: a treadmill run covered 0.00 km and the row has to say so, because
 * a missing row and a zero look nothing alike to somebody reading their own training. Only an
 * absent value (null or undefined) comes back null, and the caller drops the row for that.
 */
export function formatDistance(metres) {
  if (metres == null || Number.isNaN(Number(metres))) return null
  const value = Number(metres)
  return value >= 1000 ? `${(value / 1000).toFixed(2)} km` : `${Math.round(value)} m`
}

/** A stored duration in seconds: "46 min", "1 h 12 min", and "0 min" for a real zero. */
export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(Number(seconds))) return null
  const total = Math.round(Number(seconds))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  return h ? `${h} h ${m} min` : `${m} min`
}
