// Record: a run, ride, walk or hike, recorded by the phone.
//
// The native half (mobile/, ActivityRecorder) keeps the GPS fixes coming with the
// screen off and spools them to disk; this screen is the half the contract says
// the page owes: start, pause, resume, stop, the numbers while it runs, the GPX
// when it ends, and the queue that gets that GPX to the server.
//
// Assembled from openGym's own parts - Row, Button, Icon, EmptyState, the `.hdr`
// header and the `.list` container - so it reads as part of the app.
//
// Two rules from the contract hold everywhere below:
//   - nothing here claims to work until the plugin answered. On the web, and on a
//     phone whose recorder refused, the screen says so instead of showing zeroes.
//   - a run that Android killed is recoverable: state().spoolFile is read and the
//     track rebuilt, rather than lost.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { t } from '../lib/i18n.js'
import { Button, Row, Segmented } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'
import TrackMap from '../components/TrackMap.jsx'
import { apiFetch } from '../lib/mobile-session.js'
import {
  buildGpx,
  clockText,
  distanceText,
  enqueue,
  flushQueue,
  heartRate,
  listQueue,
  pauseLabel,
  readSpool,
  recorder,
} from '../lib/cardio.js'
import { recorderStartOptions } from '../lib/recorder-settings.js'
import { ensureLocation, onReturn } from '../lib/location-prompt.js'
import { LOCATION_OK, locationCopy, locationStatus } from '../lib/location.js'
import { useStore } from '../store/useStore.js'

const SPORTS = [
  { value: 'run', label: 'Run' },
  { value: 'ride', label: 'Ride' },
  { value: 'walk', label: 'Walk' },
  { value: 'hike', label: 'Hike' },
]

export default function Record() {
  const nav = useNavigate()
  const [support, setSupport] = useState(null) // {gps, backgroundLocation} or null when unsupported
  const [state, setState] = useState(null)
  const [sport, setSport] = useState('run')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [queued, setQueued] = useState(0)
  const [sent, setSent] = useState(null)
  const [hr, setHr] = useState(null)
  const [strap, setStrap] = useState(null)
  // What has been recorded so far, drawn as it arrives: the same points the spool
  // file holds, drained every few seconds while the service records.
  const [live, setLive] = useState([])
  // Whether this device will give a fix at all, and why not: shown as one line, never a wall.
  // Browsing the app does not depend on it; starting a recording asks instead of failing.
  const [location, setLocation] = useState(null)
  const points = useRef([])
  const startedAt = useRef(null)
  const poll = useRef(null)
  // A start that is waiting for the person to come back from the location settings.
  const pendingStart = useRef(false)

  const refreshQueue = useCallback(async () => {
    const items = await listQueue()
    setQueued(items.length)
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      const plugin = await recorder()
      if (!plugin) {
        if (!cancelled) setSupport(false)
        return
      }
      try {
        const available = await plugin.available()
        if (cancelled) return
        setSupport(available)
        const now = await plugin.state()
        if (cancelled) return
        setState(now)
        if (now?.startedAt) startedAt.current = now.startedAt
      } catch (problem) {
        if (!cancelled) {
          setSupport(false)
          setError(problem?.message || String(problem))
        }
      }
    })()
    refreshQueue()
    locationStatus().then(answer => { if (!cancelled) setLocation(answer) }).catch(() => {})
    // A person who went to the settings screen to switch location on comes back to this page:
    // re-read the answer, and start the recording they asked for if it can start now.
    const stop = onReturn(async () => {
      const answer = await locationStatus().catch(() => null)
      if (answer) setLocation(answer)
      if (answer?.state === LOCATION_OK && pendingStart.current) {
        pendingStart.current = false
        start()
      }
    })
    return () => {
      cancelled = true
      stop()
      if (poll.current) clearInterval(poll.current)
    }
  }, [refreshQueue])

  // While a recording runs, ask the service for its own numbers every second.
  useEffect(() => {
    if (poll.current) clearInterval(poll.current)
    if (!state?.recording) return undefined
    poll.current = setInterval(async () => {
      const plugin = await recorder()
      if (!plugin) return
      try {
        setState(await plugin.state())
      } catch {
        /* the service will answer again on the next tick */
      }
      await drain()
    }, 1000)
    return () => clearInterval(poll.current)
  }, [state?.recording])

  async function drain() {
    const plugin = await recorder()
    if (!plugin) return
    try {
      const { points: fresh } = await plugin.takePoints()
      if (fresh?.length) {
        points.current = points.current.concat(fresh)
        setLive(points.current.slice())
      }
    } catch {
      /* nothing to drain */
    }
  }

  async function start() {
    const plugin = await recorder()
    if (!plugin) return
    setBusy(true)
    setError(null)
    setSent(null)
    try {
      // Location off, or not allowed, is not a failure: it is a question, asked here, once.
      const where = await ensureLocation()
      setLocation(where.status)
      if (!where.ok) {
        // They took the offer, so they are on their way to the switch: start when they are back.
        pendingStart.current = where.prompted
        return
      }
      const permission = await plugin.check().catch(() => null)
      if (permission?.permission && permission.permission !== 'granted') {
        await plugin.requestPermission()
      }
      points.current = []
      setLive([])
      // Every choice Settings -> Recording holds, in the one shape start() takes: auto-pause
      // (on, five seconds of stillness, until someone says otherwise), the announcements with
      // every localized string in them, and the countdown. All three run in the service, not
      // here: see lib/recorder-settings.js and docs/mobile/capability-contract.md.
      const now = await plugin.start({
        type: sport,
        ...recorderStartOptions(undefined, { unit }),
      })
      startedAt.current = now?.startedAt || Date.now()
      setState(now)
    } catch (problem) {
      setError(
        problem?.code === 'permission'
          ? t('The app needs location permission to record. Allow it in Android settings.')
          : problem?.message || t('The recorder did not start.'),
      )
    } finally {
      setBusy(false)
    }
  }

  async function fixLocation() {
    const where = await ensureLocation()
    setLocation(where.status)
    if (!where.ok && where.prompted) pendingStart.current = true
    if (where.ok && pendingStart.current) {
      pendingStart.current = false
      start()
    }
  }

  async function pause() {
    const plugin = await recorder()
    if (!plugin) return
    try {
      setState(await plugin.pause())
    } catch (problem) {
      setError(problem?.message || String(problem))
    }
  }

  async function resume() {
    const plugin = await recorder()
    if (!plugin) return
    try {
      setState(await plugin.resume())
    } catch (problem) {
      setError(problem?.message || String(problem))
    }
  }

  async function stop() {
    const plugin = await recorder()
    if (!plugin) return
    setBusy(true)
    setError(null)
    try {
      const final = await plugin.stop()
      await drain()
      setState(final)
      const gpx = buildGpx({
        points: points.current,
        type: sport,
        startedAt: startedAt.current || final?.startedAt,
      })
      if (!gpx) {
        setError(t('That run recorded no positions, so there is nothing to save.'))
        return
      }
      await enqueue({
        gpx,
        type: sport,
        startedAt: startedAt.current || final?.startedAt,
        distanceM: final?.distanceM,
        durationMs: final?.durationMs,
      })
      await refreshQueue()
      const result = await flushQueue({ fetchImpl: apiFetch, onProgress: () => {} })
      setSent(result)
      await refreshQueue()
    } catch (problem) {
      setError(problem?.message || String(problem))
    } finally {
      setBusy(false)
    }
  }

  async function recover() {
    const plugin = await recorder()
    if (!plugin) return
    setBusy(true)
    setError(null)
    try {
      const now = await plugin.state()
      const recovered = await readSpool(now?.spoolFile)
      if (!recovered.length) {
        setError(t('The spool file held no positions to recover.'))
        return
      }
      const gpx = buildGpx({ points: recovered, type: now?.type || sport, startedAt: recovered[0].t })
      await enqueue({ gpx, type: now?.type || sport, startedAt: recovered[0].t, source: 'recovered' })
      await refreshQueue()
      await flushQueue({ fetchImpl: apiFetch })
      await refreshQueue()
    } catch (problem) {
      setError(problem?.message || String(problem))
    } finally {
      setBusy(false)
    }
  }

  async function connectStrap() {
    const plugin = await heartRate()
    if (!plugin) {
      setError(t('This phone cannot read a heart-rate strap.'))
      return
    }
    setError(null)
    try {
      const found = await plugin.scan({ timeoutMs: 8000 })
      const device = found?.devices?.[0]
      if (!device) {
        setError(t('No heart-rate strap answered. Wear it, then try again.'))
        return
      }
      const connected = await plugin.connect({ id: device.id })
      setStrap(connected?.name || device.name || t('Strap'))
      plugin.addListener('heartRate', reading => setHr(reading?.bpm ?? null))
      plugin.addListener('disconnected', () => {
        setStrap(null)
        setHr(null)
      })
    } catch (problem) {
      setError(
        problem?.code === 'permission'
          ? t('The app needs Bluetooth permission to read a strap.')
          : problem?.message || t('The strap did not connect.'),
      )
    }
  }

  async function retryQueue() {
    setBusy(true)
    try {
      setSent(await flushQueue({ fetchImpl: apiFetch }))
      await refreshQueue()
    } finally {
      setBusy(false)
    }
  }

  // Announcements speak in the units the rest of the app is in (kg means kilometres).
  const unit = useStore(s => s.S?.unit) || 'kg'

  const unsupported = support === false || (support && !support.gps)

  return (
    <>
      <div className="hdr">
        <button className="iconbtn" onClick={() => nav('/activities')} aria-label={t('Activities')}>
          <Icon name="chevronLeft" />
        </button>
        <div style={{ flex: 1, marginInlineStart: 12 }}>
          <h1>{t('Record')}</h1>
          <div className="sub">{t('Recorded by this phone')}</div>
        </div>
        <button className="iconbtn" onClick={() => nav('/settings/recorder')} aria-label={t('Recording settings')}>
          <Icon name="gear" />
        </button>
      </div>

      {/* Location off is a state, not an error: one line, one button, and the rest of the page
          stays usable. Starting a recording asks the same question (start(), below). */}
      {location && location.state !== LOCATION_OK && (
        <div className="list" style={{ marginBottom: 16 }}>
          <Row
            icon="location"
            iconTint="var(--orange)"
            title={locationCopy(location.state, { native: location.native }).title}
            subtitle={locationCopy(location.state, { native: location.native }).text}
          >
            {locationCopy(location.state, { native: location.native }).action && (
              <Button onClick={fixLocation}>
                {locationCopy(location.state, { native: location.native }).action}
              </Button>
            )}
          </Row>
        </div>
      )}

      {error && (
        <div className="list" style={{ marginBottom: 16 }}>
          <Row icon="warning" title={error} />
        </div>
      )}

      {unsupported && (
        <EmptyState
          icon="phoneScreen"
          title={t('Recording needs the Android app')}
          text={
            support === false
              ? t('This screen records with the phone’s own location service, which a browser does not have. Open the app on your phone to record.')
              : t('This phone reports no location service, so a run cannot be recorded here.')
          }
        />
      )}

      {support && support.gps && (
        <>
          {!state?.recording && (
            <>
              <div className="hdr" style={{ paddingInline: 0 }}>
                <h2 style={{ margin: 0 }}>{t('What are you doing?')}</h2>
              </div>
              <div style={{ marginBottom: 16 }}>
                <Segmented
                  options={SPORTS.map(s => ({ value: s.value, label: t(s.label) }))}
                  value={sport}
                  onChange={setSport}
                />
              </div>
              <Button variant="primary" onClick={start} disabled={busy}>
                {t('Start recording')}
              </Button>
            </>
          )}

          {state?.recording && (
            <>
              <TrackMap points={live} height={200} follow />
              <div className="list" style={{ marginBottom: 16 }}>
                <Row icon="clock" title={t('Time')} value={clockText(state.durationMs)} />
                <Row icon="mapPin" title={t('Distance')} value={distanceText(state.distanceM)} />
                {hr ? <Row icon="heart" title={t('Heart rate')} value={`${hr} bpm`} /> : null}
                {strap ? <Row icon="watch" title={t('Strap')} value={strap} /> : null}
                <Row
                  icon="location"
                  title={t('Positions')}
                  value={String(state.points ?? 0)}
                  subtitle={state.countdownRemainingSeconds > 0
                    ? t('Starting in {0}', state.countdownRemainingSeconds)
                    : t(pauseLabel(state))}
                />
              </div>
              <div style={{ display: 'flex', gap: 12 }}>
                {state.paused ? (
                  <Button variant="primary" onClick={resume} disabled={busy}>
                    {state.pausedBy === 'auto' ? t('Resume now') : t('Resume')}
                  </Button>
                ) : (
                  <Button onClick={pause} disabled={busy}>
                    {t('Pause')}
                  </Button>
                )}
                <Button onClick={stop} disabled={busy}>
                  {t('Finish')}
                </Button>
              </div>
            </>
          )}

          {!state?.recording && (
            <div className="list" style={{ marginTop: 24 }}>
              <Row
                icon="heart"
                title={t('Heart-rate strap')}
                subtitle={strap || t('Bluetooth, the standard heart-rate profile')}
                value={hr ? `${hr} bpm` : undefined}
                accessory={strap ? 'none' : 'chevron'}
                onClick={strap ? undefined : connectStrap}
              />
              {state?.spoolFile ? (
                <Row
                  icon="reset"
                  title={t('Recover the last run')}
                  subtitle={t('Read the positions this phone saved while the app was closed')}
                  accessory="chevron"
                  onClick={recover}
                />
              ) : null}
            </div>
          )}
        </>
      )}

      {(queued > 0 || sent) && (
        <div className="list" style={{ marginTop: 24 }}>
          <Row
            icon="arrowUp"
            title={t('Waiting to upload')}
            value={String(queued)}
            subtitle={
              sent
                ? t('Sent {0}, {1} still waiting', sent.sent, sent.left)
                : t('A finished run is kept until the server has it')
            }
            accessory={queued ? 'chevron' : 'none'}
            onClick={queued ? retryQueue : undefined}
          />
        </div>
      )}
    </>
  )
}
