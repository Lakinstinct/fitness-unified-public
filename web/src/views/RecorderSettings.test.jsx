// @vitest-environment happy-dom
// Settings → Recording (views/RecorderSettings.jsx): the recorder's three native behaviours are
// decided here, saved as they are changed, and nothing is claimed that the phone cannot do.
import React, { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const mocks = vi.hoisted(() => ({ unit: 'kg', plugin: null }))
vi.mock('../store/useStore.js', () => ({
  useStore: sel => sel({ S: { unit: mocks.unit } }),
}))
vi.mock('../lib/cardio.js', () => ({ recorder: async () => mocks.plugin }))
// The page is the phone app's, and the announcements' strings are only built there.
vi.mock('../lib/mobile.js', async orig => ({ ...(await orig()), MOBILE: true }))

import RecorderSettingsPage from './RecorderSettings.jsx'
import { readRecorderSettings } from '../lib/recorder-settings.js'

let host, root
beforeEach(() => {
  localStorage.clear()
  mocks.unit = 'kg'
  mocks.plugin = null
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})
afterEach(() => { act(() => root.unmount()); host.remove() })

const mount = async () => { await act(async () => { root.render(<RecorderSettingsPage />) }); await act(async () => {}) }
const rowTitled = text => [...host.querySelectorAll('.lrow')].find(r => r.querySelector('.lrow-t')?.textContent === text)
const switchIn = text => rowTitled(text).querySelector('[role="switch"]')
const choice = (row, label) => [...rowTitled(row).querySelectorAll('button')].find(b => b.textContent.trim() === label)
const click = el => act(() => el.click())

describe('Settings → Recording', () => {
  it('shows the recorder as it is: auto-pause on, announcements off, no countdown', async () => {
    await mount()
    expect(switchIn('Auto-pause').getAttribute('aria-checked')).toBe('true')
    expect(switchIn('Announce progress').getAttribute('aria-checked')).toBe('false')
    expect(choice('Start countdown', 'Off').getAttribute('aria-pressed')).toBe('true')
    expect(rowTitled('Pause after').textContent).toContain('5 s')
  })

  it('saves each change the moment it is made, since the next recording reads it', async () => {
    await mount()
    click(switchIn('Auto-pause'))
    expect(readRecorderSettings().autoPauseEnabled).toBe(false)
    click(switchIn('Announce progress'))
    expect(readRecorderSettings().enabled).toBe(true)
    click(choice('Pause after', '15 s'))
    expect(readRecorderSettings().autoPauseDelaySeconds).toBe(15)
    click(choice('Start countdown', '10 s'))
    expect(readRecorderSettings().countdownSeconds).toBe(10)
    // and the page shows what was saved when it comes back
    await mount()
    expect(switchIn('Auto-pause').getAttribute('aria-checked')).toBe('false')
    expect(switchIn('Announce progress').getAttribute('aria-checked')).toBe('true')
    expect(choice('Pause after', '15 s').getAttribute('aria-pressed')).toBe('true')
    expect(choice('Start countdown', '10 s').getAttribute('aria-pressed')).toBe('true')
  })

  it('asks how often by distance or by time, and offers the choices that match', async () => {
    await mount()
    expect(choice('How often', '1 km')).toBeTruthy()
    click(choice('Every', 'Time'))
    expect(readRecorderSettings().intervalUnit).toBe('time')
    expect(choice('How often', '5 min')).toBeTruthy()
    expect(choice('How often', '1 km')).toBeUndefined()
    click(choice('How often', '15 min'))
    expect(readRecorderSettings().timeIntervalSeconds).toBe(900)
    click(choice('Every', 'Distance'))
    click(choice('How often', '2 km'))
    expect(readRecorderSettings().distanceIntervalMeters).toBe(2000)
  })

  it('offers miles when the rest of the app is in miles', async () => {
    mocks.unit = 'lb'
    await mount()
    expect(choice('How often', '1 mi')).toBeTruthy()
    click(choice('How often', '1 mi'))
    expect(readRecorderSettings().distanceIntervalMeters).toBe(1609)
  })

  it('a pace or a speed, and whether the music is lowered', async () => {
    await mount()
    click(choice('Read out', 'Speed'))
    expect(readRecorderSettings().metric).toBe('speed')
    click(switchIn('Lower other audio'))
    expect(readRecorderSettings().duckOtherAudio).toBe(false)
  })

  it('on a browser there is no voice to hear, and the page says so instead of pretending', async () => {
    await mount()
    click([...rowTitled('Hear a sample').querySelectorAll('button')].find(b => b.textContent.trim() === 'Play'))
    await act(async () => {})
    expect(rowTitled('Hear a sample').textContent)
      .toContain('Announcements are spoken by the phone while it records, so there is nothing to hear here.')
  })

  it('with the phone’s recorder, Play asks it for the sentence a real announcement would say', async () => {
    mocks.plugin = { previewAnnouncement: vi.fn(async () => ({ text: '1.00 km in 5:00, 5:30 for the last lap, 5:20 overall' })) }
    await mount()
    click([...rowTitled('Hear a sample').querySelectorAll('button')].find(b => b.textContent.trim() === 'Play'))
    await act(async () => {})
    expect(mocks.plugin.previewAnnouncement).toHaveBeenCalled()
    expect(rowTitled('Hear a sample').textContent).toContain('1.00 km in 5:00')
  })
})
