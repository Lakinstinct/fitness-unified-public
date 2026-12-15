// Goals: how far, how long, how often, this week, this month, this year.
//
// Endurain's goals are intervals with a target. Assembled from openGym's own parts,
// like the other screens the merge adds. Progress is counted by the server from the
// activities in the current period, so nothing here stores a total that an edited
// activity could leave wrong.
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { t } from '../lib/i18n.js'
import { Button, Row, TextField, Segmented } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'

const METRICS = [
  { value: 'distance', label: 'Distance' },
  { value: 'duration', label: 'Time' },
  { value: 'count', label: 'Sessions' },
  { value: 'elevation', label: 'Climb' },
]

const PERIODS = [
  { value: 'week', label: 'Week' },
  { value: 'month', label: 'Month' },
  { value: 'year', label: 'Year' },
]

const ICON = { distance: 'mapPin', duration: 'clock', count: 'check', elevation: 'chartLine' }

/** A target and a value in the unit each metric is counted in. */
function amount(metric, value) {
  const n = Number(value || 0)
  if (metric === 'distance') return n >= 1000 ? `${(n / 1000).toFixed(1)} km` : `${Math.round(n)} m`
  if (metric === 'duration') {
    const hours = Math.floor(n / 3600)
    const minutes = Math.round((n % 3600) / 60)
    return hours ? `${hours} h ${minutes}` : `${minutes} min`
  }
  if (metric === 'elevation') return `${Math.round(n)} m`
  return String(Math.round(n))
}

async function call(path, options = {}) {
  const { apiFetch } = await import('../lib/mobile-session.js')
  const response = await apiFetch(path, {
    headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}) },
    ...options,
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.status === 204 ? null : response.json()
}

/** What the user types, in the unit the server counts in. */
function targetInMetric(metric, typed) {
  const n = Number(typed)
  if (!Number.isFinite(n) || n <= 0) return null
  if (metric === 'distance') return Math.round(n * 1000) // kilometres typed
  if (metric === 'duration') return Math.round(n * 3600) // hours typed
  return Math.round(n)
}

export default function Goals() {
  const nav = useNavigate()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [adding, setAdding] = useState(false)
  const [metric, setMetric] = useState('distance')
  const [period, setPeriod] = useState('week')
  const [typed, setTyped] = useState('40')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      setItems((await call('/api/v1/goals')).items)
      setError(null)
    } catch (problem) {
      setError(problem.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function save() {
    const target = targetInMetric(metric, typed)
    if (!target) return
    setBusy(true)
    setError(null)
    try {
      await call('/api/v1/goals', { method: 'POST', body: JSON.stringify({ metric, period, target }) })
      setAdding(false)
      await load()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(item) {
    setBusy(true)
    try {
      await call(`/api/v1/goals/${item.id}`, { method: 'DELETE' })
      await load()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="hdr">
        <button className="iconbtn" onClick={() => nav('/settings')} aria-label={t('Settings')}>
          <Icon name="chevronLeft" />
        </button>
        <div style={{ flex: 1, marginInlineStart: 12 }}>
          <h1>{t('Goals')}</h1>
          <div className="sub">{items ? t('{0} set', items.length) : t('A target for the week, month or year')}</div>
        </div>
        <button className="iconbtn" onClick={() => setAdding(v => !v)} aria-label={t('Add a goal')}>
          <Icon name={adding ? 'xmark' : 'plus'} />
        </button>
      </div>

      {error && (
        <div className="list" style={{ marginBottom: 16 }}>
          <Row icon="warning" title={error} />
        </div>
      )}

      {adding && (
        <>
          <div style={{ marginBottom: 12 }}>
            <Segmented options={METRICS.map(m => ({ value: m.value, label: t(m.label) }))} value={metric} onChange={setMetric} />
          </div>
          <div style={{ marginBottom: 12 }}>
            <Segmented options={PERIODS.map(p => ({ value: p.value, label: t(p.label) }))} value={period} onChange={setPeriod} />
          </div>
          <TextField
            value={typed}
            onChange={event => setTyped(event.target.value.replace(/[^0-9.]/g, ''))}
            placeholder={
              metric === 'distance' ? t('Kilometres') : metric === 'duration' ? t('Hours') : metric === 'elevation' ? t('Metres') : t('Sessions')
            }
            inputMode="decimal"
          />
          <div style={{ marginTop: 12, marginBottom: 20 }}>
            <Button variant="primary" onClick={save} disabled={busy || !targetInMetric(metric, typed)}>
              {t('Set the goal')}
            </Button>
          </div>
        </>
      )}

      {items && items.length === 0 && !adding && (
        <EmptyState
          icon="target"
          title={t('No goals yet')}
          text={t('A distance a week, an hour a month, four runs a week. Progress counts itself from what you record.')}
        >
          <Button icon="plus" onClick={() => setAdding(true)}>{t('Add a goal')}</Button>
        </EmptyState>
      )}

      {items && items.length > 0 && (
        <div className="list">
          {items.map(item => {
            const percent = Math.round((item.progress?.percent ?? 0) * 100)
            return (
              <Row
                key={item.id}
                icon={ICON[item.metric] || 'target'}
                title={`${t(PERIODS.find(p => p.value === item.period)?.label || item.period)}: ${amount(item.metric, item.target)}`}
                subtitle={`${amount(item.metric, item.progress?.value)} · ${percent}%`}
                value={percent >= 100 ? t('Done') : undefined}
                accessory="none"
                onClick={() => remove(item)}
              />
            )
          })}
        </div>
      )}
    </>
  )
}
