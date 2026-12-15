import { describe, expect, it } from 'vitest'
import { ANNOUNCEMENT_DEFAULTS, announcementConfig, countdownConfig, previewAnnouncement } from './announcements.js'

const onPhone = { mobile: true, languageTag: 'en-GB' }

describe('announcementConfig', () => {
  it('hands the recorder every localized string, not a number to format itself', () => {
    const config = announcementConfig({ enabled: true }, onPhone)
    expect(config.enabled).toBe(true)
    expect(config.languageTag).toBe('en-GB')
    expect(config.messageTemplate).toContain('{distance}')
    expect(config.messageTemplate).toContain('{overallMetric}')
    expect(config.metricUnitTemplate).toContain('{value}')
    expect(config.metricLabel).toBe('Pace')
    expect(config.autoPausedMessage).toBe('Paused')
  })

  it('is null off the phone: there is no service to speak', () => {
    expect(announcementConfig({ enabled: true }, { mobile: false, languageTag: 'en' })).toBeNull()
  })

  it('clamps the intervals to what the contract allows', () => {
    const tiny = announcementConfig({ ...ANNOUNCEMENT_DEFAULTS, enabled: true, distanceIntervalMeters: 1, timeIntervalSeconds: 1 }, onPhone)
    expect(tiny.distanceIntervalMeters).toBe(100)
    expect(tiny.timeIntervalSeconds).toBe(60)
    const huge = announcementConfig({ enabled: true, distanceIntervalMeters: 999999, timeIntervalSeconds: 99999 }, onPhone)
    expect(huge.distanceIntervalMeters).toBe(50000)
    expect(huge.timeIntervalSeconds).toBe(3600)
  })

  it('follows the unit and metric the user picked', () => {
    const imperial = announcementConfig({ enabled: true, useImperialUnits: true, metric: 'speed' }, onPhone)
    expect(imperial.distanceUnitTemplate).toContain('mi')
    expect(imperial.metricUnitTemplate).toContain('mph')
    expect(imperial.metricLabel).toBe('Speed')
  })

  it('is off unless asked for', () => {
    expect(announcementConfig({}, onPhone).enabled).toBe(false)
    expect(announcementConfig(undefined, onPhone).enabled).toBe(false)
  })
})

describe('previewAnnouncement', () => {
  it('returns exactly what the service would say', async () => {
    const plugin = { previewAnnouncement: async ({ announcements }) => ({ text: `for ${announcements.metricLabel}` }) }
    expect(await previewAnnouncement(plugin, { enabled: true }, onPhone)).toBe('for Pace')
  })

  it('says nothing when there is nothing to speak through', async () => {
    expect(await previewAnnouncement(null, { enabled: true }, onPhone)).toBeNull()
    expect(await previewAnnouncement({}, { enabled: true }, { mobile: false })).toBeNull()
  })
})

describe('countdownConfig', () => {
  it('is null unless a real countdown was asked for', () => {
    expect(countdownConfig({ countdownSeconds: 0 }, onPhone)).toBeNull()
    expect(countdownConfig({ countdownSeconds: 2 }, onPhone)).toBeNull()
    expect(countdownConfig({}, onPhone)).toBeNull()
    expect(countdownConfig({ countdownSeconds: 10 }, { mobile: false })).toBeNull()
  })

  it('carries the seconds, the spoken cue and the language, and nothing else', () => {
    const config = countdownConfig({ countdownSeconds: 10 }, onPhone)
    expect(config.seconds).toBe(10)
    expect(config.startCue).toBe('Go')
    expect(config.cueTemplate).toContain('{value}')
    expect(config.languageTag).toBe('en-GB')
  })

  it('clamps to the range the service accepts', () => {
    expect(countdownConfig({ countdownSeconds: 999 }, onPhone).seconds).toBe(60)
  })
})
