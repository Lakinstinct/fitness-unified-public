// The sheets that edit one activity: its name, type and visibility, the gear it was done with,
// and the confirmation that deletes it. They live beside the screen that opens them
// (views/Activities.jsx) because nothing else needs them.
//
// Every write goes to the routes the merge already serves: PATCH /api/v1/activities/{id} for the
// first two, POST /api/v1/gear/{gear_id}/assign and DELETE /api/v1/gear/{gear_id}/assign/{id}
// for gear, DELETE /api/v1/activities/{id} for the activity itself. Nothing here invents data.
import { useEffect, useState } from 'react'
import { t } from '../lib/i18n.js'
import { Button, Row, TextField, openSelectSheet } from '../components/ui.jsx'
import { useUI } from '../store/useUI.js'

async function call(path, options) {
  const { apiFetch } = await import('../lib/mobile-session.js')
  const res = await apiFetch(path, {
    ...options,
    headers: { Accept: 'application/json', ...(options?.body ? { 'Content-Type': 'application/json' } : {}) },
  })
  if (!res.ok) {
    let message = `HTTP ${res.status}`
    try {
      const body = await res.json()
      message = body?.detail?.title || body?.detail || body?.error || message
    } catch { /* not JSON */ }
    throw new Error(typeof message === 'string' ? message : `HTTP ${res.status}`)
  }
  return res.status === 204 ? null : res.json()
}

/** Endurain's scale, which is what the activity stores. */
export const VISIBILITY = () => [
  { value: '0', label: t('Public') },
  { value: '1', label: t('Followers') },
  { value: '2', label: t('Private') },
]

export const visibilityLabel = value => (VISIBILITY().find(v => v.value === String(value)) || VISIBILITY()[2]).label

/** The sports the activity's own type field carries, in the order Endurain lists them. */
export const TYPES = () => [
  ['running', 'Run'], ['walking', 'Walk'], ['hiking', 'Hike'], ['cycling', 'Ride'],
  ['swimming', 'Swim'], ['strength_training', 'Strength'], ['other', 'Activity'],
].map(([value, label]) => ({ value, label: t(label) }))

/** The same words the activity screen prints, so a sport reads "Run" here and in the header. */
export const typeLabel = value => (TYPES().find(tp => tp.value === value) || TYPES()[6]).label

/** Name, type and visibility, in one sheet. */
export function EditActivitySheet({ activity, close, onSaved }) {
  const [name, setName] = useState(activity.name || '')
  const [type, setType] = useState(activity.activity_type || 'other')
  const [visibility, setVisibility] = useState(String(activity.visibility ?? 2))
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState(null)

  const save = async () => {
    setBusy(true)
    setProblem(null)
    try {
      const saved = await call(`/api/v1/activities/${activity.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: name.trim() || null,
          activity_type: type,
          visibility: Number(visibility),
        }),
      })
      onSaved(saved)
      close()
    } catch (error) {
      setProblem(error.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>{t('Edit this activity')}</h3>
      <label className="lbl2">{t('Name')}</label>
      <TextField value={name} onChange={e => setName(e.target.value)} maxLength={80} placeholder={t('Morning loop')} />
      <div style={{ height: 12 }} />
      <Row title={t('Sport')} value={typeLabel(type)} onClick={() => openSelectSheet({
        title: t('Sport'), options: TYPES(), value: type, onChange: setType,
      })} />
      <Row title={t('Who can see it')} value={visibilityLabel(visibility)} onClick={() => openSelectSheet({
        title: t('Who can see it'), options: VISIBILITY(), value: visibility, onChange: setVisibility,
      })} />
      {problem && <div className="lbl2" style={{ color: 'var(--red)' }}>{problem}</div>}
      <div style={{ height: 12 }} />
      <Button variant="primary" onClick={save} disabled={busy}>{busy ? t('Saving…') : t('Save')}</Button>
      <div style={{ height: 8 }} />
      <Button onClick={close}>{t('Cancel')}</Button>
    </div>
  )
}

/** Which gear this activity was done with: the ones it has, and one tap to add another. */
export function GearSheet({ activity, close, onSaved }) {
  const toast = useUI(s => s.toast)
  const [items, setItems] = useState(null)
  const [problem, setProblem] = useState(null)
  const assigned = new Set((activity.gear || []).map(g => g.id))

  useEffect(() => {
    call('/api/v1/gear').then(d => setItems(d.items || [])).catch(e => setProblem(e.message))
  }, [])

  const refresh = async () => {
    const saved = await call(`/api/v1/activities/${activity.id}`)
    onSaved(saved)
  }

  const assign = async gear => {
    try {
      if (assigned.has(gear.id)) {
        await call(`/api/v1/gear/${gear.id}/assign/${activity.id}`, { method: 'DELETE' })
      } else {
        await call(`/api/v1/gear/${gear.id}/assign`, { method: 'POST', body: JSON.stringify({ activity_id: activity.id }) })
      }
      await refresh()
    } catch (error) {
      toast(error.message)
    }
  }

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>{t('Gear')}</h3>
      {problem && <div className="lbl2">{problem}</div>}
      {items && items.length === 0 && <div className="lbl2">{t('No gear yet. Add a pair of shoes or a bike in Settings → Gear.')}</div>}
      {(items || []).map(gear => (
        <Row
          key={gear.id}
          title={gear.name}
          subtitle={assigned.has(gear.id) ? t('On this activity') : t('Tap to add')}
          value={assigned.has(gear.id) ? t('Added') : ''}
          onClick={() => assign(gear)}
        />
      ))}
      <div style={{ height: 12 }} />
      <Button onClick={close}>{t('Done')}</Button>
    </div>
  )
}

/** Deleting one activity, with the name of what goes. */
export function DeleteActivitySheet({ activity, close, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState(null)
  const go = async () => {
    setBusy(true)
    setProblem(null)
    try {
      await call(`/api/v1/activities/${activity.id}`, { method: 'DELETE' })
      onDeleted()
      close()
    } catch (error) {
      setProblem(error.message)
      setBusy(false)
    }
  }
  return (
    <div>
      <h3 style={{ marginTop: 0 }}>{t('Delete this activity?')}</h3>
      <div className="lbl2">
        {t('{0}, {1} km. Its route, photos and sets go with it. This cannot be undone.', activity.name || t('This activity'), ((activity.distance_m || 0) / 1000).toFixed(2))}
      </div>
      {problem && <div className="lbl2" style={{ color: 'var(--red)' }}>{problem}</div>}
      <div style={{ height: 12 }} />
      <Button variant="danger" onClick={go} disabled={busy}>{busy ? t('Deleting…') : t('Delete it')}</Button>
      <div style={{ height: 8 }} />
      <Button onClick={close}>{t('Keep it')}</Button>
    </div>
  )
}
