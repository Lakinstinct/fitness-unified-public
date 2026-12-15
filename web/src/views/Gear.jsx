// Gear: the shoes and the bike, and how far they have gone.
//
// Endurain tracks gear as a first-class thing and this is that, assembled from
// openGym's own parts - Row, Button, TextField, Segmented, EmptyState and the
// `.hdr` header - so it reads as part of the app rather than a page bolted on.
//
// The distance is counted from the activities attributed to a piece of gear, never
// stored, so an activity that is edited or deleted later cannot leave a wrong
// total behind. The bar is what the question actually is: how much of what these
// were bought for has been used.
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { t } from '../lib/i18n.js'
import { Button, Row, TextField, Segmented } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'

const KINDS = [
  { value: 'shoes', label: 'Shoes' },
  { value: 'bike', label: 'Bike' },
  { value: 'other', label: 'Other' },
]

const ICON = { shoes: 'figureRun', bike: 'bike', other: 'gear' }

function distanceText(metres) {
  const m = Number(metres || 0)
  return m >= 1000 ? `${(m / 1000).toFixed(0)} km` : `${Math.round(m)} m`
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

export default function Gear() {
  const nav = useNavigate()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [kind, setKind] = useState('shoes')
  const [expected, setExpected] = useState('800')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const answer = await call('/api/v1/gear')
      setItems(answer.items)
      setError(null)
    } catch (problem) {
      setError(problem.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function save() {
    if (!name.trim()) return
    setBusy(true)
    setError(null)
    try {
      const km = Number(expected)
      await call('/api/v1/gear', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          kind,
          expected_distance_m: Number.isFinite(km) && km > 0 ? Math.round(km * 1000) : null,
        }),
      })
      setName('')
      setExpected('800')
      setAdding(false)
      await load()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function retire(item) {
    setBusy(true)
    try {
      const today = new Date().toISOString().slice(0, 10)
      await call(`/api/v1/gear/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ retired_on: item.retired_on ? null : today }),
      })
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
          <h1>{t('Gear')}</h1>
          <div className="sub">
            {items ? t('{0} in use', items.filter(i => !i.retired_on).length) : t('Shoes, bikes, and how far they have gone')}
          </div>
        </div>
        <button className="iconbtn" onClick={() => setAdding(v => !v)} aria-label={t('Add gear')}>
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
            <Segmented options={KINDS.map(k => ({ value: k.value, label: t(k.label) }))} value={kind} onChange={setKind} />
          </div>
          <TextField value={name} onChange={event => setName(event.target.value)} placeholder={t('Pegasus 41')} />
          <div style={{ height: 12 }} />
          <TextField
            value={expected}
            onChange={event => setExpected(event.target.value.replace(/[^0-9.]/g, ''))}
            placeholder={t('Expected kilometres')}
            inputMode="decimal"
          />
          <div style={{ marginTop: 12, marginBottom: 20 }}>
            <Button variant="primary" onClick={save} disabled={busy || !name.trim()}>
              {t('Add')}
            </Button>
          </div>
        </>
      )}

      {items && items.length === 0 && !adding && (
        <EmptyState
          icon="gear"
          title={t('No gear yet')}
          text={t('Add a pair of shoes or a bike, and every activity you attribute to it adds up here.')}
        >
          <Button icon="plus" onClick={() => setAdding(true)}>{t('Add gear')}</Button>
        </EmptyState>
      )}

      {items && items.length > 0 && (
        <div className="list">
          {items.map(item => {
            const wear = item.wear == null ? null : Math.round(item.wear * 100)
            return (
              <Row
                key={item.id}
                icon={ICON[item.kind] || 'gear'}
                title={item.name}
                subtitle={[
                  item.retired_on ? t('Retired') : t('In use'),
                  item.expected_distance_m
                    ? t('{0} of {1}', distanceText(item.total_distance_m), distanceText(item.expected_distance_m))
                    : distanceText(item.total_distance_m),
                  wear == null ? null : `${wear}%`,
                ]
                  .filter(Boolean)
                  .join(' · ')}
                value={wear == null ? undefined : wear >= 90 ? t('Replace') : undefined}
                accessory="none"
                onClick={() => retire(item)}
              />
            )
          })}
        </div>
      )}
    </>
  )
}
