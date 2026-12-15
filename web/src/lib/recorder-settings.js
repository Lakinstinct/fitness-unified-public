// The recorder's own settings: auto-pause, the spoken announcements and the start countdown.
//
// The contract (docs/mobile/capability-contract.md) has the phone do all of this with the WebView
// frozen, and the page hand it the choices - and every localized string - once, when a recording
// starts. This module is where those choices live, so Record and Settings -> Recording read the
// same object instead of each deciding for itself.
//
// They are preferences about this phone's recorder, not secrets and not something the server needs:
// plain storage, the way the announcements have been kept since they were ported. Nothing stored
// means the defaults below, so an older app that never had this screen records exactly as before.
import { ANNOUNCEMENT_DEFAULTS, announcementConfig, countdownConfig, readAnnouncementSettings } from './announcements.js'
import { MOBILE } from './mobile.js'

export const RECORDER_DEFAULTS = {
  // On, with five seconds of stillness: Endurain's own default, and the reason a run through
  // traffic lights does not count the standing at the lights.
  autoPauseEnabled: true,
  autoPauseDelaySeconds: 5,
  // 0 is no countdown: the recording starts at the tap.
  countdownSeconds: 0,
}

// The announcements keep their own key (lib/announcements.js) so a recording started by a version
// of the app without this screen still finds the choices it was given.
const KEY = 'fu.recorder.settings'

const clamp = (value, low, high) => Math.min(high, Math.max(low, value))
const num = (value, fallback) => (Number.isFinite(+value) ? +value : fallback)

/** Every setting the recorder reads, defaults first, then what the phone remembers. */
export function readRecorderSettings() {
  let stored = null
  try {
    stored = JSON.parse(globalThis.localStorage?.getItem(KEY) || 'null')
  } catch {
    stored = null
  }
  return {
    ...ANNOUNCEMENT_DEFAULTS,
    ...RECORDER_DEFAULTS,
    ...(readAnnouncementSettings() || {}),
    ...(stored || {}),
  }
}

/** Saves a patch over what is there now, and hands back the whole object. */
export function writeRecorderSettings(patch) {
  const next = { ...readRecorderSettings(), ...(patch || {}) }
  try {
    globalThis.localStorage?.setItem(KEY, JSON.stringify(next))
  } catch {
    /* private mode: the choices stay for this session only */
  }
  return next
}

/**
 * The auto-pause the recorder is handed. The service clamps the delay to 1-600 s itself; doing it
 * here too means the screen and the recorder cannot disagree about what a stored number means.
 */
export function autoPauseConfig(settings) {
  const merged = { ...RECORDER_DEFAULTS, ...(settings || {}) }
  return {
    enabled: merged.autoPauseEnabled === true,
    delaySeconds: Math.round(clamp(num(merged.autoPauseDelaySeconds, RECORDER_DEFAULTS.autoPauseDelaySeconds), 1, 600)),
  }
}

/**
 * Everything `start()` takes, built from the settings in one place: `{ autoPause, announcements?,
 * countdown? }`. The announcements and the countdown are absent when the recorder cannot have them
 * (a browser, or a build without the service), which is what keeps the page from claiming a
 * feature the phone does not have.
 *
 * `unit` is the profile's unit ('kg' or 'lb'): a recording announces in the units the rest of the
 * app is in, rather than in a unit of its own.
 */
export function recorderStartOptions(settings, { mobile = MOBILE, languageTag, unit } = {}) {
  const merged = { ...readRecorderSettings(), ...(settings || {}) }
  const announcements = announcementConfig(
    { ...merged, useImperialUnits: unit ? unit !== 'kg' : merged.useImperialUnits === true },
    { mobile, languageTag },
  )
  const countdown = countdownConfig(merged, { mobile, languageTag })
  return {
    autoPause: autoPauseConfig(merged),
    ...(announcements ? { announcements } : {}),
    ...(countdown ? { countdown } : {}),
  }
}
