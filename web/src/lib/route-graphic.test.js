import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  clean,
  haversineM,
  routeGeometry,
  splitGaps,
  usable,
} from './route-graphic.js'

const fixture = JSON.parse(
  readFileSync(new URL('../../../shared/route-fixture.json', import.meta.url), 'utf8'),
)

// Two clusters about 5 km apart, the way a paused recording comes back.
const PAUSED = [
  [12.9716, 77.5946],
  [12.9726, 77.5956],
  [12.9736, 77.5966],
  [12.9936, 77.6166],
  [12.9946, 77.6176],
]

describe('route geometry', () => {
  it('draws the same line as the backend', () => {
    const drawn = routeGeometry(fixture.points, {
      width: fixture.width,
      padding: fixture.padding,
      minHeight: fixture.min_height,
      maxHeight: fixture.max_height,
      maxGapM: fixture.max_gap_m,
    })
    expect(drawn).not.toBeNull()
    expect(drawn.paths).toEqual(fixture.expected.paths)
    expect(drawn.viewBox).toBe(fixture.expected.view_box)
    expect([drawn.start, drawn.end]).toEqual(fixture.expected.start_end)
    expect(drawn.pointCount).toBe(fixture.expected.point_count)
  })

  it('needs two positions to draw anything', () => {
    expect(routeGeometry([])).toBeNull()
    expect(routeGeometry([[12.9716, 77.5946]])).toBeNull()
    expect(routeGeometry([[12.9716, 77.5946], [12.9716, 77.5946]])).toBeNull()
  })

  it('draws a pause as a gap, not a straight line across it', () => {
    const segments = splitGaps(clean(PAUSED), 1000)
    expect(segments.map(segment => segment.length)).toEqual([3, 2])
    expect(routeGeometry(PAUSED).paths).toHaveLength(2)
    // The same fixes with a generous gap are one line, and it crosses the pause.
    expect(routeGeometry(PAUSED, { maxGapM: 100000 }).paths).toHaveLength(1)
  })

  it('drops values that are not positions', () => {
    expect(usable([null, 1])).toBe(false)
    expect(usable([true, 12])).toBe(false) // Number(true) is 1
    expect(usable(['', 12])).toBe(false)
    expect(usable([91, 0])).toBe(false)
    expect(usable([0, 181])).toBe(false)
    expect(usable([0, 0])).toBe(false) // the null island a failed fix reports
    expect(usable([Number.NaN, 12])).toBe(false)
    expect(usable([1])).toBe(false)
    expect(usable([12.9716, 77.5946])).toBe(true)

    const noisy = [[Number.NaN, 1], [12.9716, 77.5946], [12.9726, 77.5956], [0, 0]]
    expect(routeGeometry(noisy).pointCount).toBe(2)
  })

  it('takes the shape of the route, within limits', () => {
    // An out-and-back along one road is very wide and very short.
    const flat = [[12.9716, 77.5946], [12.9716, 77.6946]]
    expect(routeGeometry(flat, { minHeight: 120 }).height).toBe(120)

    // A square loop comes out square rather than letterboxed.
    const square = [[12.97, 77.59], [12.97, 77.69], [13.07, 77.69], [13.07, 77.59], [12.97, 77.59]]
    const drawn = routeGeometry(square)
    expect(drawn.height).toBeGreaterThan(900)
    expect(drawn.height).toBeLessThanOrEqual(1200)

    // A long north-south line hits the cap rather than becoming a column.
    const tall = [[12.97, 77.59], [13.97, 77.59]]
    expect(routeGeometry(tall).height).toBe(1200)
  })

  it('measures the distance travelled', () => {
    // One degree of latitude is about 111 km.
    expect(Math.abs(haversineM([12, 77], [13, 77]) - 111195)).toBeLessThan(200)
    expect(routeGeometry([[12, 77], [13, 77]]).distanceM).toBeGreaterThan(111000)
  })
})
