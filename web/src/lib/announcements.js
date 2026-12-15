// Spoken progress announcements: the SPA's half of the recorder's announcement support.
//
// The design is Endurain's (docs/mobile/capability-contract.md, "Spoken progress
// announcements"): the page hands over every localized string once, and the native
// side only substitutes values. That is what lets a recording keep announcing with
// the WebView frozen, and it keeps the translations here where the rest live.
//
// So this module builds that config object from the user's settings and the app's
// own strings. Nothing here speaks: the service does, on the phone, with the screen
// off. On the web there is no service and `announcementConfig` returns null.
import { t } from './i18n.js'
import { MOBILE } from './mobile.js'

export const ANNOUNCEMENT_DEFAULTS = {
  enabled: false,
  intervalUnit: 'distance',
  distanceIntervalMeters: 1000,
  timeIntervalSeconds: 300,
  metric: 'pace',
  useImperialUnits: false,
  duckOtherAudio: true,
}

// Where the settings live. Plain storage on purpose: these are choices, not secrets,
// and the recorder reads them at the moment a recording starts.
const KEY = 'fu.recorder.announcements'

export function readAnnouncementSettings() {
  try {
    return JSON.parse(globalThis.localStorage?.getItem(KEY) || 'null')
  } catch {
    return null
  }
}

export function writeAnnouncementSettings(value) {
  try {
    globalThis.localStorage?.setItem(KEY, JSON.stringify(value || {}))
  } catch {
    /* private mode: the settings stay for this session only */
  }
}

const clamp = (value, low, high) => Math.min(high, Math.max(low, value))
const num = (value, fallback) => (Number.isFinite(+value) ? +value : fallback)

/** The config the recorder is handed, or null when it cannot announce at all. */
export function announcementConfig(settings, { mobile = MOBILE, languageTag } = {}) {
  if (!mobile) return null
  const merged = { ...ANNOUNCEMENT_DEFAULTS, ...(settings || {}) }
  const tag = languageTag || (typeof navigator !== 'undefined' && navigator.language) || 'en'
  const metric = merged.metric === 'speed' ? 'speed' : 'pace'
  const km = !merged.useImperialUnits
  return {
    enabled: merged.enabled === true,
    languageTag: tag,
    intervalUnit: merged.intervalUnit === 'time' ? 'time' : 'distance',
    distanceIntervalMeters: Math.round(clamp(num(merged.distanceIntervalMeters, 1000), 100, 50000)),
    timeIntervalSeconds: Math.round(clamp(num(merged.timeIntervalSeconds, 300), 60, 3600)),
    useImperialUnits: merged.useImperialUnits === true,
    metric,
    distanceUnitTemplate: km ? t('{value} km') : t('{value} mi'),
    metricUnitTemplate: metric === 'speed'
      ? (km ? t('{value} km/h') : t('{value} mph'))
      : (km ? t('{value} min/km') : t('{value} min/mi')),
    metricLabel: metric === 'speed' ? t('Speed') : t('Pace'),
    // The placeholders may be reordered or left out by a translation; nothing else
    // in the sentence is interpreted.
    messageTemplate: t('{distance} in {duration}, {lapMetric} for the last lap, {overallMetric} overall'),
    autoPausedMessage: t('Paused'),
    autoResumedMessage: t('Resumed'),
    noPaceMessage: t('no pace'),
    duckOtherAudio: merged.duckOtherAudio !== false,
  }
}

/** The sentence a real announcement would say, for the settings screen to play. */
export async function previewAnnouncement(plugin, settings, options) {
  const config = announcementConfig(settings, options)
  if (!plugin || !config) return null
  const answer = await plugin.previewAnnouncement({ announcements: config })
  return answer?.text || null
}

/** The start countdown, or null when the user did not ask for one.

 *  It runs in the service, not here: Android freezes the WebView within seconds of the
 *  app going to the background, so a countdown driven by the page would stall exactly
 *  when the phone is put away. The page only says how long and what to say.
 */
export function countdownConfig(settings, { mobile = MOBILE, languageTag } = {}) {
  if (!mobile) return null
  const seconds = Math.round(clamp(num(settings?.countdownSeconds, 0), 0, 60))
  if (seconds < 3) return null
  const tag = languageTag || (typeof navigator !== 'undefined' && navigator.language) || 'en'
  return {
    seconds,
    // The numbers are spoken from this template, so a language that reads digits
    // differently can change it without touching the service.
    cueTemplate: t('{value}'),
    startCue: t('Go'),
    voice: true,
    languageTag: tag,
  }
}
