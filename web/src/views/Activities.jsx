// Activities: imported from a watch or a phone, and the strength sets inside them.
//
// This screen is not one of openGym's own: openGym has no activity import. It is
// assembled from openGym's own parts - Row, Button, Icon, EmptyState, the `.hdr`
// header, the `.list` container and the app's tokens - so it reads as part of the
// same app. The data comes from the merged API (/api/v1), which is the Endurain
// side of the merge.
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { t } from '../lib/i18n.js'
import { Button, Row } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'
import LineChart from '../components/LineChart.jsx'
import TrackMap, { trackOf } from '../components/TrackMap.jsx'
import { unitMarkers, splits as splitsOf, elevationSeries, climb, atDistance, formatDistance, formatDuration } from '../lib/activity-geo.js'
import { useUI } from '../store/useUI.js'
import { EditActivitySheet, GearSheet, DeleteActivitySheet, visibilityLabel } from '../components/ActivitySheets.jsx'
import SplitsTable from '../components/SplitsTable.jsx'
import ActivityRoute from '../components/ActivityRoute.jsx'

async function apiGet(path) {
  // lib/mobile-session.js: a cookie in the browser, a bearer token on the phone.
  const { apiFetch } = await import('../lib/mobile-session.js')
  const res = await apiFetch(path, { headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}


const TYPE_LABEL = {
  strength_training: 'Strength',
  running: 'Run',
  cycling: 'Ride',
  swimming: 'Swim',
  walking: 'Walk',
  hiking: 'Hike',
  other: 'Activity',
}

export default function Activities() {
  const nav = useNavigate()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const file = useRef(null)

  async function load() {
    try {
      const listing = await apiGet('/api/v1/activities?limit=50')
      setItems(listing.items)
      setError(null)
    } catch (problem) {
      setError(problem.message)
    }
  }

  useEffect(() => { load() }, [])

  async function upload(event) {
    const picked = event.target.files?.[0]
    event.target.value = ''
    if (!picked) return
    setBusy(true)
    setError(null)
    try {
      const body = new FormData()
      body.append('file', picked)
      const { apiFetch } = await import('../lib/mobile-session.js')
      const accepted = await apiFetch('/api/v1/activities/import', {
        method: 'POST',
        body,
        // The server refuses a bare value: RFC 9651 wants a quoted string.
        headers: { 'Idempotency-Key': `"${crypto.randomUUID()}"` },
      })
      if (!accepted.ok) throw new Error(`HTTP ${accepted.status}`)
      const { job_id: jobId } = await accepted.json()
      for (let attempt = 0; attempt < 30; attempt += 1) {
        const job = await apiGet(`/api/v1/activities/import/${jobId}`)
        if (job.status === 'done') break
        if (job.status === 'failed') throw new Error(job.error || t('The file could not be read'))
        await new Promise((resolve) => setTimeout(resolve, 600))
      }
      await load()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="hdr">
      <button className="iconbtn" data-back="/stats" onClick={() => nav('/stats')} aria-label={t('Stats')}><Icon name="chevronLeft" /></button>
      <div style={{ flex: 1, marginInlineStart: 12 }}>
        <h1>{t('Activities')}</h1>
        <div className="sub">{items ? items.length : 0} {t('imported')}</div>
      </div>
      <button className="iconbtn" onClick={() => nav('/record')} aria-label={t('Record a run')}>
        <Icon name="figureRun" />
      </button>
      <button className="iconbtn" onClick={() => file.current?.click()} aria-label={t('Import a file')} disabled={busy}>
        <Icon name="plus" />
      </button>
      <input ref={file} type="file" accept=".fit,.gpx,.tcx" onChange={upload} style={{ display: 'none' }} />
    </div>

    {busy && <div className="sub" style={{ marginBottom: 12 }}>{t('Importing…')}</div>}
    {error && <div className="sub" style={{ color: 'var(--red)', marginBottom: 12 }}>{error}</div>}

    {items && items.length === 0 && (
      <EmptyState
        icon="figureRun"
        title={t('No activities yet')}
        text={t('Import a .fit, .gpx or .tcx file from your watch or phone. A strength file keeps its sets, with the exercise, weight and reps.')}
      >
        <Button icon="plus" onClick={() => file.current?.click()}>{t('Import a file')}</Button>
      </EmptyState>
    )}

    {items && items.length > 0 && (
      <div className="list">
        {items.map((item) => (
          <Row
            key={item.id}
            icon="figureRun"
            title={item.name || t(TYPE_LABEL[item.activity_type] || 'Activity')}
            subtitle={[
              new Date(item.start_time).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }),
              TYPE_LABEL[item.activity_type] ? t(TYPE_LABEL[item.activity_type]) : null,
              formatDistance(item.distance_m),
              formatDuration(item.total_elapsed_time_s),
            ].filter(Boolean).join(' · ')}
            accessory="chevron"
            onClick={() => nav(`/activities/${item.id}`)}
          />
        ))}
      </div>
    )}
  </>
}

export function ActivityDetail() {
  const nav = useNavigate()
  const { id } = useParams()
  const [activity, setActivity] = useState(null)
  const [error, setError] = useState(null)
  const [series, setSeries] = useState([])
  const [track, setTrack] = useState([])
  // The other streams the route screen needs: distance, height, speed and heart rate at each
  // sample. Whatever the file did not carry stays absent, and the screen says nothing about it.
  const [geo, setGeo] = useState({})
  const [serverSplits, setServerSplits] = useState(null)
  const [scrub, setScrub] = useState(null)
  const [candidates, setCandidates] = useState(null)
  const [linkError, setLinkError] = useState(null)
  const [photos, setPhotos] = useState([])
  const [photoBusy, setPhotoBusy] = useState(false)
  const photoInput = useRef(null)

  useEffect(() => {
    apiGet(`/api/v1/activities/${id}`).then(setActivity).catch((problem) => setError(problem.message))
  }, [id])

  // The logged sessions this activity could be the same workout as, when it is
  // not already linked to one: two records of one workout are counted twice until
  // they are joined (docs/ARCHITECTURE.md).
  useEffect(() => {
    if (!activity || activity.session_id) return
    apiGet(`/api/v1/activities/${id}/session-candidates`)
      .then(answer => setCandidates(answer.items))
      .catch(() => setCandidates([]))
  }, [activity, id])

  // The bytes of a photo, shown from the media store. The store needs the session,
  // so an <img src> will not do on the phone: the bytes are fetched and handed to
  // the browser as an object URL.
  useEffect(() => {
    let gone = false
    const made = []
    ;(async () => {
      const { apiFetch } = await import('../lib/mobile-session.js')
      const out = []
      for (const item of activity?.media || []) {
        try {
          const answer = await apiFetch(`/api/media/${item.hash}`)
          if (!answer.ok) continue
          const url = URL.createObjectURL(await answer.blob())
          made.push(url)
          out.push({ ...item, url })
        } catch {
          /* a photo the store no longer has simply does not show */
        }
      }
      if (!gone) setPhotos(out)
    })()
    return () => {
      gone = true
      made.forEach(url => URL.revokeObjectURL(url))
    }
  }, [activity])

  async function addPhoto(event) {
    const picked = event.target.files?.[0]
    event.target.value = ''
    if (!picked) return
    setPhotoBusy(true)
    setLinkError(null)
    try {
      const bytes = new Uint8Array(await picked.arrayBuffer())
      const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))]
        .map(b => b.toString(16).padStart(2, '0'))
        .join('')
      const { apiFetch } = await import('../lib/mobile-session.js')
      const stored = await apiFetch(`/api/media/${digest}`, {
        method: 'PUT',
        headers: { 'Content-Type': picked.type || 'application/octet-stream' },
        body: bytes,
      })
      if (!stored.ok) throw new Error(`HTTP ${stored.status}`)
      const linked = await apiFetch(`/api/v1/activities/${id}/media`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hash: digest, mime: picked.type }),
      })
      if (!linked.ok) throw new Error(`HTTP ${linked.status}`)
      setActivity(await apiGet(`/api/v1/activities/${id}`))
    } catch (problem) {
      setLinkError(problem.message)
    } finally {
      setPhotoBusy(false)
    }
  }

  async function dropPhoto(hash) {
    const { apiFetch } = await import('../lib/mobile-session.js')
    await apiFetch(`/api/v1/activities/${id}/media/${hash}`, { method: 'DELETE' })
    setActivity(await apiGet(`/api/v1/activities/${id}`))
  }

  async function link(sessionId) {
    setLinkError(null)
    try {
      const { apiFetch } = await import('../lib/mobile-session.js')
      const answer = await apiFetch(`/api/v1/activities/${id}/link-session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId }),
      })
      if (!answer.ok) throw new Error(`HTTP ${answer.status}`)
      setActivity(await apiGet(`/api/v1/activities/${id}`))
      setCandidates([])
    } catch (problem) {
      setLinkError(problem.message)
    }
  }

  // Where it went. The parsers keep positions as one `latlng` stream of pairs
  // (gpx.py and fit.py both), so that is what is read; a file with no positions —
  // a strength session, a treadmill run — has no track and the map does not appear.
  useEffect(() => {
    if (!activity?.streams?.latlng) return undefined
    let gone = false
    apiGet(`/api/v1/activities/${id}/streams/latlng`)
      .then(answer => {
        if (gone || !answer) return
        setTrack(trackOf(answer.values))
      })
      .catch(() => {})
    return () => {
      gone = true
    }
  }, [activity, id])

  // Everything the route screen needs beside the line: distance, height, speed and heart
  // rate at each sample. Only the streams this activity actually carries are asked for, so a
  // file without a heart rate does not send the page looking for one.
  useEffect(() => {
    if (!activity) return undefined
    const have = activity.streams || {}
    let gone = false
    const one = name => (have[name]
      ? apiGet(`/api/v1/activities/${id}/streams/${name}`).then(answer => answer?.values || null).catch(() => null)
      : Promise.resolve(null))
    Promise.all(['time', 'distance', 'altitude', 'speed', 'heart_rate'].map(one)).then(([time, distanceStream, altitude, speed, heart_rate]) => {
      if (gone) return
      setGeo({ time, distance: distanceStream, altitude, speed, heart_rate })
    })
    return () => { gone = true }
  }, [activity, id])

  // The per-kilometre table, computed on the server from the same stored samples. It is fetched
  // once per activity; if it cannot be reached the view falls back to working it out locally.
  useEffect(() => {
    if (!activity) return
    let gone = false
    apiGet(`/api/v1/activities/${id}/splits`).then(payload => {
      if (!gone) setServerSplits(payload)
    }).catch(() => {})
    return () => { gone = true }
  }, [activity, id])

  // A heart-rate curve, drawn with openGym's own chart: the streams are stored per
  // sample, so the points are just (timestamp, value) pairs.
  useEffect(() => {
    if (!activity?.streams?.heart_rate) return
    Promise.all([
      apiGet(`/api/v1/activities/${id}/streams/time`).catch(() => null),
      apiGet(`/api/v1/activities/${id}/streams/heart_rate`).catch(() => null),
    ]).then(([time, hr]) => {
      if (!time || !hr) return
      const points = []
      for (let i = 0; i < time.values.length; i += 1) {
        const value = hr.values[i]
        if (!value) continue
        points.push({ t: time.values[i] * 1000, y: value })
      }
      setSeries(points)
    })
  }, [activity, id])

  if (error) return <div className="hdr"><button className="iconbtn" data-back="/activities" onClick={() => nav('/activities')} aria-label={t('Back')}><Icon name="chevronLeft" /></button><div className="sub">{error}</div></div>
  if (!activity) return null

  // The numbers the route screen reads, all of them from the stored samples: a marker on the
  // fix where each kilometre was passed, the splits those markers cut the run into, the
  // elevation profile, and what the streams held at the point the scrub sits on.
  const routeStreams = { latlng: track, distance: geo.distance, time: geo.time, speed: geo.speed, heart_rate: geo.heart_rate }
  const markers = unitMarkers(routeStreams)
  const kmSplits = splitsOf(routeStreams)
  // The server computes the same table once; this is the fallback for when it cannot be reached,
  // so an offline phone still draws the rows it can work out from the stored samples.
  const localSplits = kmSplits.length ? {
    unit: 'km',
    strides_available: false,
    fastest_index: kmSplits.length > 1 ? kmSplits.reduce((best, row, i) => (row.pace < kmSplits[best].pace ? i : best), 0) + 1 : null,
    splits: kmSplits.map((row, i) => ({
      index: i + 1,
      label: row.label,
      metres: row.metres,
      seconds: row.seconds,
      pace_s_per_km: row.pace,
      elevation_gain_m: null,
      elevation_loss_m: null,
      average_hr: null,
      strides: null,
    })),
  } : null
  const table = serverSplits && serverSplits.splits && serverSplits.splits.length ? serverSplits : localSplits
  const profile = elevationSeries({ latlng: track, distance: geo.distance, altitude: geo.altitude })
  const hills = (activity.elevation_gain_m != null || activity.elevation_loss_m != null)
    ? { up: Math.round(activity.elevation_gain_m || 0), down: Math.round(activity.elevation_loss_m || 0) }
    : climb({ altitude: geo.altitude })
  const scrubbed = scrub == null ? null : atDistance(routeStreams, scrub)
  const clock = seconds => `${Math.floor(seconds / 60)}:${String(Math.round(seconds % 60)).padStart(2, '0')}`
  const heights = profile.map(([, value]) => value)
  const low = heights.length ? Math.min(...heights) : 0
  const high = heights.length ? Math.max(...heights) : 0
  const maxX = profile.length ? profile[profile.length - 1][0] || 1 : 1
  const spanY = high - low || 1
  const profilePath = profile
    .map(([metres, value], i) => `${i ? 'L' : 'M'}${((metres / maxX) * 300).toFixed(1)} ${(86 - ((value - low) / spanY) * 80).toFixed(1)}`)
    .join(' ')

  // Average pace, the headline Endurain leads with: the stored average speed when the file
  // carried one, otherwise distance over time. Shown only when there is a distance to pace.
  const paceSecondsPerKm = (() => {
    const metres = activity.distance_m || 0
    if (metres <= 0) return null
    if (activity.average_speed_mps > 0) return 1000 / activity.average_speed_mps
    if (activity.total_elapsed_time_s > 0) return activity.total_elapsed_time_s / (metres / 1000)
    return null
  })()
  const pace = paceSecondsPerKm == null ? null : `${clock(paceSecondsPerKm)} /km`

  const active = (activity.sets || []).filter((item) => item.set_type !== 'rest')
  const volume = active.reduce((total, item) => total + (item.weight_kg || 0) * (item.repetitions || 0), 0)

  return <>
    <div className="hdr">
      <button className="iconbtn" data-back="/activities" onClick={() => nav('/activities')} aria-label={t('Activities')}><Icon name="chevronLeft" /></button>
      <div style={{ flex: 1, marginInlineStart: 12 }}>
        <h1>{activity.name || t('Activity')}</h1>
        <div className="sub">
          {/* The place leads, the way Endurain's header does: "BENGALURU, INDIA · 14 Dec 2026".
              The server sends it as Nominatim writes it ("Bengaluru, India") and the view is the
              only place it is set in caps. An activity whose start point could not be looked up
              has no place and the line simply starts with the date. */}
          {activity.place ? <>{String(activity.place).toUpperCase()}{' · '}</> : null}
          {new Date(activity.start_time).toLocaleString()} · {TYPE_LABEL[activity.activity_type] ? t(TYPE_LABEL[activity.activity_type]) : activity.activity_type}
          {' · '}{visibilityLabel(activity.visibility)}
        </div>
      </div>
      <button className="iconbtn" aria-label={t('Edit this activity')} onClick={() => useUI.getState().openSheet(close => (
        <EditActivitySheet activity={activity} close={close} onSaved={setActivity} />
      ))}><Icon name="pencil" /></button>
      <button className="iconbtn" aria-label={t('Delete this activity')} onClick={() => useUI.getState().openSheet(close => (
        <DeleteActivitySheet activity={activity} close={close} onDeleted={() => nav('/activities')} />
      ))}><Icon name="trash" /></button>
    </div>

    <div className="list" style={{ marginBottom: 16 }}>
      {/* A row appears when the activity has the value, and a real zero is a value: a treadmill
          run covered 0.00 km and burned 0 kcal, and printing nothing there reads as a lost field.
          Only a genuinely absent figure (null, never sent) hides its row. */}
      {formatDuration(activity.total_elapsed_time_s) != null ? <Row icon="clock" title={t('Duration')} value={formatDuration(activity.total_elapsed_time_s)} /> : null}
      {formatDistance(activity.distance_m) != null ? <Row icon="mapPin" title={t('Distance')} value={formatDistance(activity.distance_m)} /> : null}
      {activity.average_hr != null ? <Row icon="heart" title={t('Heart rate')} value={`${activity.average_hr} / ${activity.max_hr ?? activity.average_hr}`} /> : null}
      {activity.calories != null ? <Row icon="flame" title={t('Calories')} value={String(activity.calories)} /> : null}
      {hills ? <Row icon="stairs" title={t('Climb')} value={`${hills.up} m up · ${hills.down} m down`} /> : null}
      {pace ? <Row icon="stopwatch" title={t('Average pace')} value={pace} /> : null}
      <Row
        icon="bike"
        title={t('Gear')}
        value={(activity.gear || []).map(g => g.name).join(', ') || t('None')}
        onClick={() => useUI.getState().openSheet(close => (
          <GearSheet activity={activity} close={close} onSaved={setActivity} />
        ))}
      />
    </div>

    {track.length > 1 && <>
      <div className="row between" style={{ marginBottom: 8 }}>
        <h2 style={{ margin: 0 }}>{t('Route')}</h2>
        <Button size="sm" icon="expand" onClick={() => useUI.getState().openSheet(close => (
          <div>
            <h3>{t('The route')}</h3>
            <TrackMap points={track} markers={markers} focus={scrubbed?.point || null} zoom height={Math.round((typeof window !== 'undefined' ? window.innerHeight : 700) * 0.62)} />
            <div className="small muted">{t('{0} markers, one per kilometre', markers.length)}</div>
            <div style={{ height: 12 }} />
            <Button onClick={close}>{t('Close')}</Button>
          </div>
        ), { wide: true })}>{t('Expand')}</Button>
      </div>
      <TrackMap points={track} markers={markers} focus={scrubbed?.point || null} zoom />
    </>}

    {profile.length > 1 && <div className="list" style={{ marginBottom: 16 }}>
      <Row icon="chartLine" title={t('Elevation')} value={t('{0} m to {1} m', Math.round(low), Math.round(high))} />
      <div style={{ padding: '0 12px 12px' }}>
        {/* The profile as it is stored: distance along, height up. No smoothing, and the
            x axis is the route's own metres rather than a date axis. */}
        <svg viewBox="0 0 300 90" width="100%" height="90" role="img" aria-label={t('Elevation profile')} preserveAspectRatio="none">
          <path d={`${profilePath} L300 90 L0 90 Z`} fill="var(--acc)" opacity="0.18" />
          <path d={profilePath} fill="none" stroke="var(--acc)" strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
        </svg>
        <div className="row between small muted">
          <span>0 km</span>
          <span>{t('{0} m to {1} m', Math.round(low), Math.round(high))}</span>
          <span>{(profile[profile.length - 1][0] / 1000).toFixed(1)} km</span>
        </div>
      </div>
    </div>}

    {table && <SplitsTable table={table} />}

    {geo.distance && geo.time && <div className="list" style={{ marginBottom: 16, padding: 12 }}>
      <div className="small muted">{t('Scrub the route')}</div>
      <input type="range" min={0} max={Math.round(geo.distance[geo.distance.length - 1] || 0)} step={10}
        value={scrub ?? 0} aria-label={t('Scrub the route')}
        onChange={event => setScrub(Number(event.target.value))} style={{ width: '100%' }} />
      {scrubbed && <div className="small">
        {t('At {0} km', (scrubbed.at / 1000).toFixed(2))}
        {scrubbed.speed != null ? ` · ${(scrubbed.speed * 3.6).toFixed(1)} km/h` : ''}
        {scrubbed.hr != null ? ` · ${scrubbed.hr} bpm` : ''}
        {scrubbed.speed == null && scrubbed.hr == null ? ` · ${t('no speed or heart rate in this file')}` : ''}
      </div>}
    </div>}

    {/* The same track, drawn rather than mapped: no tiles, no request, and
        it follows the theme on its own. */}
    <ActivityRoute points={track} />

    <div className="hdr" style={{ paddingInline: 0 }}>
      <h2 style={{ margin: 0 }}>{t('Photos')}</h2>
      <button className="iconbtn" onClick={() => photoInput.current?.click()} aria-label={t('Add a photo')} disabled={photoBusy}>
        <Icon name="plus" />
      </button>
      <input ref={photoInput} type="file" accept="image/*" onChange={addPhoto} style={{ display: 'none' }} />
    </div>
    {photos.length === 0 ? (
      <div className="sub" style={{ marginBottom: 16 }}>{t('A picture of the route, the view, the machine.')}</div>
    ) : (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8, marginBottom: 16 }}>
        {photos.map(photo => (
          <img
            key={photo.hash}
            src={photo.url}
            alt={t('Activity photo')}
            onClick={() => dropPhoto(photo.hash)}
            style={{ width: '100%', aspectRatio: '1', objectFit: 'cover', borderRadius: 12 }}
          />
        ))}
      </div>
    )}

    {(activity.session_id || (candidates && candidates.length > 0) || linkError) && (
      <div className="list" style={{ marginBottom: 16 }}>
        {activity.session_id ? (
          <Row
            icon="link"
            title={t('Same workout as a logged session')}
            subtitle={t('One workout, two records: the totals count it once')}
          />
        ) : (
          <>
            <Row
              icon="linkDashed"
              title={t('Is this the same workout as one you logged?')}
              subtitle={t('Join the two and it counts once in your totals')}
            />
            {(candidates || []).map(candidate => (
              <Row
                key={candidate.id}
                icon="dumbbell"
                title={candidate.name}
                subtitle={new Date(candidate.started_at).toLocaleString()}
                accessory="chevron"
                onClick={() => link(candidate.id)}
              />
            ))}
            {linkError && <Row icon="warning" title={linkError} />}
          </>
        )}
      </div>
    )}

    {series.length > 1 && <>
      <div className="hdr" style={{ paddingInline: 0 }}><h2 style={{ margin: 0 }}>{t('Heart rate')}</h2></div>
      <div style={{ marginBottom: 16 }}>
        <LineChart points={series} unit="bpm" ariaLabel={t('Heart rate over the activity')} />
      </div>
    </>}

    {active.length > 0 && <>
      <div className="hdr" style={{ paddingInline: 0 }}>
        <h2 style={{ margin: 0 }}>{t('Sets')}</h2>
        <div className="sub" style={{ marginInlineStart: 'auto' }}>{active.length} · {Math.round(volume)} kg</div>
      </div>
      <div className="list">
        {active.map((item, index) => (
          <Row
            key={item.id}
            title={item.exercise_name || t('Unknown exercise')}
            subtitle={`${t('Set')} ${index + 1}${item.set_type && item.set_type !== 'active' ? ' · ' + item.set_type : ''}`}
            value={`${item.weight_kg || 0} kg × ${item.repetitions ?? '—'}`}
          />
        ))}
      </div>
    </>}

    {activity.laps?.length > 0 && <>
      <div className="hdr" style={{ paddingInline: 0 }}><h2 style={{ margin: 0 }}>{t('Laps')}</h2></div>
      <div className="list">
        {activity.laps.map((lap) => (
          <Row key={lap.index} title={`${t('Lap')} ${lap.index + 1}`} subtitle={formatDistance(lap.distance_m) || ''} value={lap.elapsed_time_s ? `${Math.round(lap.elapsed_time_s)} s` : ''} />
        ))}
      </div>
    </>}
  </>
}
