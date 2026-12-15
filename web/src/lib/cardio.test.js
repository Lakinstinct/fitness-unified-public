// The GPX builder is the SPA's half of the recorder, so it is tested on its own:
// a track that reaches the server must carry the positions, the times and the
// heart rate the service recorded, and must never invent a point it did not get.
import { describe, expect, it } from 'vitest'
import { buildGpx, clockText, distanceText, isoTime, pauseLabel } from './cardio.js'

const point = (over = {}) => ({ t: Date.UTC(2026, 11, 15, 6, 30, 0), lat: 12.9716, lon: 77.5946, ...over })

describe('buildGpx', () => {
  it('writes a GPX 1.1 track with time, elevation, speed and heart rate', () => {
    const gpx = buildGpx({
      points: [
        point({ alt: 920.5, speed: 3.2, hr: 142 }),
        point({ t: Date.UTC(2026, 11, 15, 6, 30, 5), lat: 12.9718, hr: 148 }),
      ],
      type: 'run',
      name: 'Morning run',
      startedAt: Date.UTC(2026, 11, 15, 6, 30, 0),
    })
    expect(gpx).toContain('<gpx version="1.1" creator="fitness-unified"')
    expect(gpx).toContain('xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"')
    expect(gpx).toContain('<name>Morning run</name>')
    expect(gpx).toContain('<type>run</type>')
    expect(gpx).toContain('lat="12.9716000" lon="77.5946000"')
    expect(gpx).toContain('<ele>920.50</ele>')
    expect(gpx).toContain('<time>2026-12-15T06:30:00Z</time>')
    expect(gpx).toContain('<gpxtpx:hr>142</gpxtpx:hr>')
    expect(gpx).toContain('<gpxtpx:speed>3.200</gpxtpx:speed>')
    // Two points, two track points.
    expect(gpx.match(/<trkpt /g)).toHaveLength(2)
  })

  it('drops a point with no fix instead of writing 0,0', () => {
    const gpx = buildGpx({
      points: [point(), { t: 1, lat: 0, lon: 0 }, { t: 2 }, point({ lat: 12.98 })],
      type: 'ride',
    })
    expect(gpx.match(/<trkpt /g)).toHaveLength(2)
  })

  it('answers null when nothing usable was recorded', () => {
    expect(buildGpx({ points: [] })).toBeNull()
    expect(buildGpx({ points: [{ t: 1, lat: 0, lon: 0 }] })).toBeNull()
    expect(buildGpx({})).toBeNull()
  })

  it('escapes a name that would otherwise break the document', () => {
    const gpx = buildGpx({ points: [point()], type: 'walk', name: 'A & B <ride>' })
    expect(gpx).toContain('<name>A &amp; B &lt;ride&gt;</name>')
  })

  it('keeps a heart rate that arrives as a string, which the plugin may send', () => {
    const gpx = buildGpx({ points: [point({ hr: '151' })] })
    expect(gpx).toContain('<gpxtpx:hr>151</gpxtpx:hr>')
  })
})

describe('the numbers the screen shows', () => {
  it('formats a duration as a clock, not as raw milliseconds', () => {
    expect(clockText(0)).toBe('0:00')
    expect(clockText(65_000)).toBe('1:05')
    expect(clockText(3_725_000)).toBe('1:02:05')
  })

  it('formats distance in the profile unit', () => {
    expect(distanceText(400)).toBe('400 m')
    expect(distanceText(5200)).toBe('5.20 km')
    expect(distanceText(1609.344, 'mi')).toBe('1.00 mi')
  })

  it('writes an ISO time in UTC, which is what GPX wants', () => {
    expect(isoTime(Date.UTC(2026, 0, 2, 3, 4, 5))).toBe('2026-01-02T03:04:05Z')
  })
})

describe('pauseLabel', () => {
  it('says the phone paused it, not the user', () => {
    expect(pauseLabel({ recording: true, paused: true, pausedBy: 'auto' })).toBe('Auto-paused')
    expect(pauseLabel({ recording: true, paused: true, pausedBy: 'user' })).toBe('Paused')
    // A pause with no reason recorded is still the user's as far as the screen knows.
    expect(pauseLabel({ recording: true, paused: true })).toBe('Paused')
  })

  it('is quiet when nothing is recording', () => {
    expect(pauseLabel({ recording: false })).toBe('Idle')
    expect(pauseLabel(null)).toBe('Idle')
    expect(pauseLabel({ recording: true, paused: false })).toBe('Recording')
  })
})
