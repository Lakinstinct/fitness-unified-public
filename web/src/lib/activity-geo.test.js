import { describe, it, expect } from 'vitest'
import { between, cumulative, unitMarkers, splits, elevationSeries, climb, atDistance, formatDistance, formatDuration } from './activity-geo.js'

// 4 km along a straight line of latitude, one sample every 100 m, 30 s apart.
const latlng = []
const distance = []
const time = []
const altitude = []
const speed = []
const heart_rate = []
for (let i = 0; i <= 40; i += 1) {
  latlng.push([12.9 + i * 0.0009, 77.6])
  distance.push(i * 100)
  time.push(1_700_000_000 + i * 30)
  altitude.push(900 + i)
  speed.push(3.33)
  heart_rate.push(140 + (i % 5))
}

describe('between', () => {
  it('measures a real distance', () => {
    expect(between([12.9, 77.6], [12.9, 77.61])).toBeGreaterThan(1000)
  })
})

describe('cumulative', () => {
  it('uses the stored distance stream when there is one', () => {
    expect(cumulative({ distance })[3]).toBe(300)
  })
  it('falls back to the positions', () => {
    const cum = cumulative({ latlng })
    expect(cum[0]).toBe(0)
    expect(cum[40]).toBeGreaterThan(3900)
  })
  it('gives null when there is neither', () => {
    expect(cumulative({})).toBeNull()
  })
})

describe('unitMarkers', () => {
  it('puts one marker on every whole kilometre, on a real fix', () => {
    const markers = unitMarkers({ latlng, distance })
    expect(markers.map(m => m.label)).toEqual(['1', '2', '3', '4'])
    expect(markers.every(m => latlng.includes(m.point))).toBe(true)
    expect(markers[0].index).toBe(10)
  })
  it('uses miles when asked', () => {
    expect(unitMarkers({ latlng, distance, unit: 'mi' }).map(m => m.label)).toEqual(['1', '2'])
  })
  it('gives nothing without positions', () => {
    expect(unitMarkers({ distance })).toEqual([])
  })
})

describe('splits', () => {
  it('cuts the run at every kilometre and keeps the tail', () => {
    const parts = splits({ latlng, distance, time })
    expect(parts.length).toBe(4)
    expect(parts[0].seconds).toBe(300)
    expect(parts.every(p => p.pace > 0)).toBe(true)
  })
  it('gives nothing without a time stream', () => {
    expect(splits({ latlng, distance })).toEqual([])
  })
})

describe('elevationSeries and climb', () => {
  it('pairs height with distance, one per sample', () => {
    const series = elevationSeries({ latlng, distance, altitude })
    expect(series.length).toBe(41)
    expect(series[0]).toEqual([0, 900])
  })
  it('adds the climb and the descent it can see', () => {
    expect(climb({ altitude })).toEqual({ up: 40, down: 0 })
    expect(climb({ altitude: [900, 903, 900] })).toEqual({ up: 3, down: 3 })
  })
  it('gives null without heights', () => {
    expect(climb({})).toBeNull()
  })
})

describe('atDistance', () => {
  it('reports the nearest stored sample as stored', () => {
    const at = atDistance({ latlng, distance, time, speed, heart_rate }, 1234)
    expect(at.at).toBe(1200)
    expect(at.hr).toBe(140 + (12 % 5))
    expect(at.speed).toBeCloseTo(3.33, 2)
    expect(at.point).toEqual(latlng[12])
  })
  it('is null for a missing stream rather than a guess', () => {
    const at = atDistance({ latlng, distance }, 500)
    expect(at.hr).toBeNull()
    expect(at.speed).toBeNull()
  })
})


describe('the stat formatters', () => {
  it('prints a real zero rather than nothing', () => {
    // A treadmill run: 0 m covered, 0 s elapsed is impossible but 0 kcal and 0 m climb happen.
    expect(formatDistance(0)).toBe('0 m')
    expect(formatDuration(0)).toBe('0 min')
  })

  it('returns null only for an absent value, which is what hides a row', () => {
    expect(formatDistance(null)).toBeNull()
    expect(formatDistance(undefined)).toBeNull()
    expect(formatDuration(null)).toBeNull()
    expect(formatDuration(undefined)).toBeNull()
  })

  it('prints the units the screen uses', () => {
    expect(formatDistance(7295.12)).toBe('7.30 km')
    expect(formatDistance(295)).toBe('295 m')
    expect(formatDuration(2800)).toBe('46 min')
    expect(formatDuration(4320)).toBe('1 h 12 min')
  })
})
