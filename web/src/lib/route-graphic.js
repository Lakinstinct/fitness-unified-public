// The geometry behind the route graphic.
//
// One activity's route, projected and fitted to a canvas, as path data. The same
// functions exist in the backend (backend/app/modules/visualisations/track.py) for
// a share image and for the all-activities poster, and
// shared/route-fixture.json holds the case both must agree on.
//
// Nothing here touches the network, the DOM or React: given positions it returns
// numbers, which is what makes it testable on its own.

export const EARTH_RADIUS_M = 6371008.8

// A recording that pauses does not teleport. A jump longer than this between two
// consecutive fixes starts a new stroke instead of drawing a line across the map.
export const MAX_GAP_M = 1000

// The canvas is in arbitrary units and scaled by CSS, so this sets the resolution
// of the path data rather than the size on screen.
export const WIDTH = 1000
export const PADDING = 8
export const MIN_HEIGHT = 120
export const MAX_HEIGHT = 1200

/**
 * A stored value as a number, or NaN.
 *
 * Explicit rather than Number(), because Number(null) is 0 and Number(true) is 1,
 * while Python's float(None) raises: two languages reading the same JSON must not
 * disagree about what a position is.
 */
export function number(value) {
  if (typeof value === 'number') return value
  if (typeof value === 'string' && value.trim() !== '') return Number(value)
  return Number.NaN
}

/** Whether a stored value is a position: two finite numbers, in range, not the null island. */
export function usable(pair) {
  if (!Array.isArray(pair) || pair.length < 2) return false
  const lat = number(pair[0])
  const lon = number(pair[1])
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    Math.abs(lat) <= 90 &&
    Math.abs(lon) <= 180 &&
    !(lat === 0 && lon === 0)
  )
}

/** The positions in a stream, as [lat, lon], with everything else dropped. */
export function clean(points) {
  const out = []
  for (const pair of points || []) {
    if (usable(pair)) out.push([number(pair[0]), number(pair[1])])
  }
  return out
}

/** Ground distance in metres between two [lat, lon] pairs. */
export function haversineM(a, b) {
  const rad = Math.PI / 180
  const lat1 = a[0] * rad
  const lat2 = b[0] * rad
  const dlat = (b[0] - a[0]) * rad
  const dlon = (b[1] - a[1]) * rad
  const h = Math.sin(dlat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dlon / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(h)))
}

/**
 * How far apart two fixes may be before the recording is treated as paused.
 *
 * A gap is a hole, not simply a long step. The boundary is ten times the usual
 * step between fixes, and never under maxGapM: a track sampled once a kilometre
 * must not be shredded into unconnected dots, while one sampled every five
 * seconds that vanishes for two minutes must be broken. Two fixes are one line,
 * and there is no cadence to judge them by.
 */
export function gapThreshold(points, maxGapM = MAX_GAP_M) {
  if (points.length < 3) return Number.POSITIVE_INFINITY
  const steps = points
    .slice(1)
    .map((point, index) => haversineM(points[index], point))
    .sort((a, b) => a - b)
  return Math.max(maxGapM, 10 * steps[Math.floor(steps.length / 2)])
}

/** Break a track where the recording paused, so no stroke crosses the gap. */
export function splitGaps(points, maxGapM = MAX_GAP_M) {
  const threshold = gapThreshold(points, maxGapM)
  const segments = []
  let current = []
  for (const point of points) {
    if (current.length && haversineM(current[current.length - 1], point) > threshold) {
      segments.push(current)
      current = [point]
    } else {
      current.push(point)
    }
  }
  if (current.length) segments.push(current)
  return segments.filter(segment => segment.length >= 2)
}

/** Web mercator in the unit square, y growing down so it maps onto SVG. */
export function project([lat, lon]) {
  const x = (lon + 180) / 360
  const y = 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI)
  return [x, y]
}

// Coordinates are positive in this space, so this rounds half up in both
// languages; Python's round() would round halves to even and the two would drift.
const tenth = value => Math.floor(value * 10 + 0.5) / 10
const fmt = value => tenth(value).toFixed(1)

function fit(points, { width, padding, minHeight, maxHeight }) {
  const xs = points.map(point => point[0])
  const ys = points.map(point => point[1])
  const minX = Math.min(...xs)
  const maxX = Math.max(...xs)
  const minY = Math.min(...ys)
  const maxY = Math.max(...ys)
  const rawSpanX = maxX - minX
  const rawSpanY = maxY - minY
  const spanX = Math.max(rawSpanX, 1e-12)
  const spanY = Math.max(rawSpanY, 1e-12)
  // The canvas takes the shape of the route, within limits: a 10:1 out-and-back
  // should not become a hairline, and a square loop should not become a letterbox.
  const height = Math.min(Math.max((width * spanY) / spanX, minHeight), maxHeight)
  const innerW = width - 2 * padding
  const innerH = height - 2 * padding
  const scale = Math.min(innerW / spanX, innerH / spanY)
  return {
    width,
    height,
    rawSpanX,
    rawSpanY,
    minX,
    minY,
    scale,
    offsetX: padding + (innerW - spanX * scale) / 2,
    offsetY: padding + (innerH - spanY * scale) / 2,
  }
}

const strokeOf = (segment, box) =>
  'M ' +
  segment
    .map(([x, y]) => `${fmt(box.offsetX + (x - box.minX) * box.scale)} ${fmt(box.offsetY + (y - box.minY) * box.scale)}`)
    .join(' L ')

/**
 * Everything the SVG needs for one activity, or null if there is no route in it.
 *
 * null is the answer for a strength session, a treadmill run, or a file whose
 * positions were all unusable: the caller draws nothing rather than an empty frame.
 */
export function routeGeometry(points, options = {}) {
  const {
    width = WIDTH,
    padding = PADDING,
    minHeight = MIN_HEIGHT,
    maxHeight = MAX_HEIGHT,
    maxGapM = MAX_GAP_M,
  } = options

  const positions = clean(points)
  const segments = splitGaps(positions, maxGapM)
  if (!segments.length) return null

  const projected = segments.map(segment => segment.map(project))
  const box = fit(projected.flat(), { width, padding, minHeight, maxHeight })
  // Every fix in the same place: a dot is not a route.
  if (box.rawSpanX < 1e-9 && box.rawSpanY < 1e-9) return null
  const distance = positions
    .slice(1)
    .reduce((total, point, index) => total + haversineM(positions[index], point), 0)

  const first = projected[0][0]
  const last = projected[projected.length - 1][projected[projected.length - 1].length - 1]

  return {
    viewBox: `0 0 ${fmt(box.width)} ${fmt(box.height)}`,
    width: tenth(width),
    height: tenth(box.height),
    paths: projected.map(segment => strokeOf(segment, box)),
    pointCount: positions.length,
    segmentCount: segments.length,
    distanceM: tenth(distance),
    start: [
      tenth(box.offsetX + (first[0] - box.minX) * box.scale),
      tenth(box.offsetY + (first[1] - box.minY) * box.scale),
    ],
    end: [
      tenth(box.offsetX + (last[0] - box.minX) * box.scale),
      tenth(box.offsetY + (last[1] - box.minY) * box.scale),
    ],
  }
}
