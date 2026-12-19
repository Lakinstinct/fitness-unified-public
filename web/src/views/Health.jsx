// Health: what the phone's health store already knows, on one screen.
//
// Built to the native contract in docs/mobile/capability-contract.md, which was
// read from HealthConnectPlugin.java rather than from memory:
//
//   - status() comes first, and when it is not 'available' the body carries only
//     status, granted and available: reading `read` before that check would throw
//     on exactly the phones that need the fallback (Android 13 and lower without
//     the app, Android Go).
//   - every read returns only the kinds whose permission was granted, so an empty
//     list means "not allowed" just as easily as "nothing recorded". status().read
//     tells the two apart, and this screen never guesses between them.
//   - only the read names the build declares (status().available) are rendered.
//
// The readings themselves come from openGym's own reader (lib/health-sync.js), so
// this file presents data the app already keeps rather than a second copy of it.
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useStore } from '../store/useStore.js'
import { t } from '../lib/i18n.js'
import { loadHealth, healthStatus, readHealth, openHealthConnect } from '../lib/health-sync.js'
import { vitalsSummary } from '../lib/vitals.js'
import { isoOf } from '../lib/format.ts'
import { Row, Button } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'

// The read names this screen presents, in the plugin's own vocabulary, with the
// openGym-side flag each one needs before its data can be trusted.
const KINDS = [
  { name: 'steps', label: 'Steps', icon: 'footsteps' },
  { name: 'sleep', label: 'Sleep', icon: 'moon' },
  { name: 'restingHeartRate', label: 'Resting heart rate', icon: 'heart' },
  { name: 'hrv', label: 'Heart rate variability', icon: 'activity' },
  { name: 'weight', label: 'Weight', icon: 'scale' },
  { name: 'bodyFat', label: 'Body fat', icon: 'body' },
  { name: 'leanMass', label: 'Lean mass', icon: 'body' },
  { name: 'boneMass', label: 'Bone mass', icon: 'body' },
  { name: 'bodyWater', label: 'Body water', icon: 'body' },
  { name: 'bmr', label: 'Basal metabolic rate', icon: 'flame' },
]

const BODY_KIND = { bodyFat: 'fat', leanMass: 'lean', boneMass: 'bone', bodyWater: 'water', bmr: 'bmr' }

const round = (value, places = 0) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return null
  return String(Math.round(n * 10 ** places) / 10 ** places)
}

const sleepText = (hours) => {
  if (!hours) return null
  const minutes = Math.round(hours * 60)
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')}`
}

/** The latest body reading of each kind, from the health file. */
function latestBody(body) {
  const out = {}
  if (!body || typeof body !== 'object') return out
  for (const [key, value] of Object.entries(body)) {
    if (!value || typeof value !== 'object') continue
    const days = Object.keys(value).filter((k) => /^\d{4}-\d{2}-\d{2}$/.test(k)).sort()
    if (days.length) {
      const day = days[days.length - 1]
      for (const [kind, reading] of Object.entries(value[day] || {})) {
        const number = typeof reading === 'object' ? reading?.v ?? reading?.kg : reading
        if (number != null) out[kind] = number
      }
    } else if (typeof value.v === 'number' || typeof value.kg === 'number') {
      out[key] = value.v ?? value.kg
    }
  }
  return out
}

export default function Health() {
  const nav = useNavigate()
  const S = useStore((s) => s.S)
  const [status, setStatus] = useState(null)
  const [health, setHealth] = useState(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(null)

  async function refresh() {
    setStatus(await healthStatus())
    setHealth(await loadHealth())
  }

  useEffect(() => { refresh() }, [])

  const today = isoOf(new Date())
  const vitals = health ? vitalsSummary(health.vitals || {}, today) : null
  const body = health ? latestBody(health.body) : {}
  const weights = health?.weights && typeof health.weights === 'object' ? health.weights : {}
  const latestWeight = Object.entries(weights).sort(([a], [b]) => (a < b ? 1 : -1))[0]

  // Nothing at all is claimed before the status is known.
  if (!status) {
    return <div className="hdr"><div style={{ flex: 1, marginInlineStart: 12 }}><h1>{t('Health')}</h1><div className="sub">{t('Checking this phone…')}</div></div></div>
  }

  // unsupported: the contract says the feature is absent, so the screen says so
  // and offers nothing that would fail.
  if (status.status === 'unsupported') {
    return <>
      <div className="hdr">
        <button className="iconbtn" data-back="/stats" onClick={() => nav('/stats')} aria-label={t('Stats')}><Icon name="chevronLeft" /></button>
        <div style={{ flex: 1, marginInlineStart: 12 }}><h1>{t('Health')}</h1></div>
      </div>
      <EmptyState
        icon="heart"
        title={t('This phone has no Health Connect')}
        text={t('Health readings come from the phone’s own health store. Without it nothing is read here, and nothing is missing: your workouts and weigh-ins are still in the app.')}
      />
    </>
  }

  if (status.status === 'missing' || status.status === 'update') {
    return <>
      <div className="hdr">
        <button className="iconbtn" data-back="/stats" onClick={() => nav('/stats')} aria-label={t('Stats')}><Icon name="chevronLeft" /></button>
        <div style={{ flex: 1, marginInlineStart: 12 }}><h1>{t('Health')}</h1></div>
      </div>
      <EmptyState
        icon="heart"
        title={status.status === 'update' ? t('Health Connect needs an update') : t('Health Connect is not installed')}
        text={t('Install or update Health Connect, then come back to this screen.')}
      >
        <Button icon="external" onClick={openHealthConnect}>{t('Open Health Connect')}</Button>
      </EmptyState>
    </>
  }

  // From here on the status is 'available' and the read map exists.
  const declared = Array.isArray(status.available) ? status.available : []
  const allowed = status.read || {}
  const shown = KINDS.filter((kind) => declared.includes(kind.name))
  const anyAllowed = shown.some((kind) => allowed[kind.name])

  function valueFor(kind) {
    if (kind.name === 'steps') return round(vitals?.steps)
    if (kind.name === 'sleep') return sleepText(vitals?.sleepH)
    if (kind.name === 'restingHeartRate') return vitals?.rhr ? `${round(vitals.rhr)} bpm` : null
    if (kind.name === 'hrv') return vitals?.hrv ? `${round(vitals.hrv)} ms` : null
    if (kind.name === 'weight') return latestWeight ? `${round(latestWeight[1], 1)} kg` : null
    const key = BODY_KIND[kind.name]
    const value = key ? body[key] : null
    if (value == null) return null
    if (kind.name === 'bodyFat') return `${round(value, 1)} %`
    if (kind.name === 'bmr') return `${round(value)} kcal`
    return `${round(value, 1)} kg`
  }

  async function readNow() {
    setBusy(true)
    setNote(null)
    try {
      await readHealth(useStore.getState, { force: true })
      await refresh()
    } catch (problem) {
      setNote(problem?.message === 'permission'
        ? t('Health Connect refused: allow access, then try again.')
        : t('Health Connect did not answer. Try again in a moment.'))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="hdr">
      <button className="iconbtn" data-back="/stats" onClick={() => nav('/stats')} aria-label={t('Stats')}><Icon name="chevronLeft" /></button>
      <div style={{ flex: 1, marginInlineStart: 12 }}>
        <h1>{t('Health')}</h1>
        <div className="sub">{t('From Health Connect, on this phone only')}</div>
      </div>
      {anyAllowed && <button className="iconbtn" onClick={readNow} disabled={busy} aria-label={t('Read now')}><Icon name="refresh" /></button>}
    </div>

    {note && <div className="sub" style={{ color: 'var(--red)', marginBottom: 12 }}>{note}</div>}

    {!anyAllowed && (
      <EmptyState
        icon="heart"
        title={t('Nothing allowed yet')}
        text={t('Allow access to read steps, sleep, heart rate and body measurements from this phone’s health store. Nothing leaves the phone.')}
      >
        <Button icon="check" onClick={openHealthConnect} disabled={busy}>{t('Choose what to share')}</Button>
      </EmptyState>
    )}

    {anyAllowed && (
      <div className="list">
        {shown.map((kind) => {
          const on = Boolean(allowed[kind.name])
          const value = on ? valueFor(kind) : null
          return (
            <Row
              key={kind.name}
              icon={kind.icon}
              title={t(kind.label)}
              // Three states, never blurred into one: off, allowed but empty, and a reading.
              subtitle={on ? (value ? null : t('Allowed, nothing recorded yet')) : t('Not allowed')}
              value={on ? (value || '–') : t('Off')}
            />
          )
        })}
      </div>
    )}

    {anyAllowed && (
      <div className="list" style={{ marginTop: 16 }}>
        <Row icon="history" title={t('Workouts')} subtitle={t('Sessions the phone recorded are in History')} accessory="chevron" onClick={() => nav('/history')} />
        <Row icon="settings" title={t('Change what is shared')} accessory="chevron" onClick={openHealthConnect} />
      </div>
    )}
  </>
}
