// @vitest-environment happy-dom
// The recorder's settings (lib/recorder-settings.js): what Record hands the native service when a
// recording starts, and that a choice made on Settings → Recording is what it hands over.
import { beforeEach, describe, expect, it } from 'vitest'
import {
  RECORDER_DEFAULTS,
  autoPauseConfig,
  readRecorderSettings,
  recorderStartOptions,
  writeRecorderSettings,
} from './recorder-settings.js'

beforeEach(() => localStorage.clear())

describe('what the recorder is handed', () => {
  it('with nothing stored, is Endurain’s own default: auto-pause on, five seconds, no countdown', () => {
    const settings = readRecorderSettings()
    expect(settings.autoPauseEnabled).toBe(true)
    expect(settings.autoPauseDelaySeconds).toBe(5)
    expect(settings.countdownSeconds).toBe(0)
    expect(autoPauseConfig(settings)).toEqual({ enabled: true, delaySeconds: 5 })
  })

  it('keeps a choice across reads, and merges a patch over the rest', () => {
    writeRecorderSettings({ autoPauseEnabled: false })
    writeRecorderSettings({ countdownSeconds: 10 })
    const settings = readRecorderSettings()
    expect(settings.autoPauseEnabled).toBe(false)
    expect(settings.countdownSeconds).toBe(10)
    expect(settings.autoPauseDelaySeconds).toBe(5)
    expect(JSON.parse(localStorage.getItem('fu.recorder.settings')).countdownSeconds).toBe(10)
  })

  it('still reads the announcements an older version stored under their own key', () => {
    localStorage.setItem('fu.recorder.announcements', JSON.stringify({ enabled: true, distanceIntervalMeters: 2000 }))
    const settings = readRecorderSettings()
    expect(settings.enabled).toBe(true)
    expect(settings.distanceIntervalMeters).toBe(2000)
    // and the newer key wins over it once something has been chosen here
    writeRecorderSettings({ distanceIntervalMeters: 5000 })
    expect(readRecorderSettings().distanceIntervalMeters).toBe(5000)
  })

  it('holds the pause delay to the range the service accepts', () => {
    expect(autoPauseConfig({ autoPauseEnabled: true, autoPauseDelaySeconds: 0 }).delaySeconds).toBe(1)
    expect(autoPauseConfig({ autoPauseEnabled: true, autoPauseDelaySeconds: 5000 }).delaySeconds).toBe(600)
    expect(autoPauseConfig({ autoPauseEnabled: true, autoPauseDelaySeconds: 'x' }).delaySeconds).toBe(5)
    expect(autoPauseConfig({ autoPauseEnabled: 'yes' }).enabled).toBe(false)
  })

  it('hands the countdown only when one was asked for', () => {
    expect(recorderStartOptions({ countdownSeconds: 0 }, { mobile: true })).not.toHaveProperty('countdown')
    expect(recorderStartOptions({ countdownSeconds: 2 }, { mobile: true })).not.toHaveProperty('countdown')
    const ten = recorderStartOptions({ countdownSeconds: 10 }, { mobile: true, languageTag: 'en-GB' })
    expect(ten.countdown).toMatchObject({ seconds: 10, voice: true, languageTag: 'en-GB' })
  })

  it('hands the announcements with every string in them, in the profile’s units', () => {
    const on = { enabled: true, intervalUnit: 'distance', distanceIntervalMeters: 1000, metric: 'pace' }
    const km = recorderStartOptions(on, { mobile: true }).announcements
    expect(km.distanceUnitTemplate).toBe('{value} km')
    expect(km.metricUnitTemplate).toBe('{value} min/km')
    const mi = recorderStartOptions(on, { mobile: true, unit: 'lb' }).announcements
    expect(mi.useImperialUnits).toBe(true)
    expect(mi.distanceUnitTemplate).toBe('{value} mi')
    expect(mi.metricUnitTemplate).toBe('{value} min/mi')
  })

  it('in a browser, hands the auto-pause but neither of the things a page cannot do', () => {
    const options = recorderStartOptions({ enabled: true, countdownSeconds: 10 }, { mobile: false })
    expect(options.autoPause).toEqual({ enabled: true, delaySeconds: 5 })
    expect(options).not.toHaveProperty('announcements')
    expect(options).not.toHaveProperty('countdown')
  })

  it('a stored value from another version cannot break the shape', () => {
    localStorage.setItem('fu.recorder.settings', '{not json')
    expect(readRecorderSettings()).toMatchObject(RECORDER_DEFAULTS)
  })
})
