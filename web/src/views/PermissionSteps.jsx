// Phone app, first start: the permission steps between the onboarding choice and the app
// (lib/onboarding-perms.js decides which are due). One step per screen with a single Continue
// that always goes on to the OS dialog (App Review 5.1.1(iv): no way to skip the real ask from
// our own screen; "Don't allow" there is the user's no), and the app as soon as the list is through. A step with nothing to ask never renders, so a phone
// that already allowed everything goes straight on without a flash of this screen.
//
// The words for the Android steps come from the permission catalogue (mobile/permissions/catalog.json),
// generated into permissions.generated.json, so a new ask cannot appear here without a plain-English
// reason written for it, and the repository doc, the API and the app all say the same thing. The two
// iPhone-era steps keep their copy here as literal t() calls, because those strings are already
// translated in every locale pack and moving them into a generated file would lose that.
import { useEffect, useState } from 'react'
import { useStore } from '../store/useStore.js'
import { t } from '../lib/i18n.js'
import { pendingSteps, markStepSeen } from '../lib/onboarding-perms.js'
import Icon from '../components/Icon.jsx'
import { Button } from '../components/ui.jsx'
import DATA from '../permissions.generated.json'

// What each step says. Literal t() calls, so check-source-strings sees them; a new step adds its
// own entry here and its check/request in onboarding-perms.js.
const COPY = {
  notifications: () => ({
    icon: 'bell',
    title: t('Never miss the end of a rest'),
    body: t('openGym can tap you on the shoulder when a rest is over, even with the phone locked in your pocket.'),
    lines: [t('Rest timer, right on the lock screen'), t('Training reminders, only if you switch them on')],
  }),
  appleHealth: () => ({
    icon: 'heart',
    title: t('Your workouts in Apple Health'),
    body: t('openGym can save every workout and weigh-in to Apple Health, and your Apple Watch can show your heart rate while you lift.'),
    lines: [t('Workouts and weigh-ins saved to Apple Health'), t('Heart rate per set on your Apple Watch'), t('Switch it off anytime in Settings')],
    foot: t('You can change it anytime in Settings.'),
  }),
}

// The generated steps, by id: title, body and the two or three lines under it.
const GENERATED = Object.fromEntries((DATA.first_start || []).map(s => [s.id, s]))
const generatedCopy = step => {
  const g = GENERATED[step.id]
  if (!g || !g.title) return null
  return { icon: g.icon || 'info', title: g.title, body: g.body || '', lines: g.lines || [], foot: g.foot }
}

export default function PermissionSteps({ steps: given = null }) {
  const done = useStore(s => s.finishPermSteps)
  const [steps, setSteps] = useState(null)
  const [i, setI] = useState(0)
  const [busy, setBusy] = useState(false)
  // `given` is for the tests and the preview build: the real screen asks onboarding-perms.js.
  useEffect(() => {
    if (given) { setSteps(given); return }
    pendingSteps().then(setSteps).catch(() => setSteps([]))
  }, [given])
  const step = steps && steps[i]
  useEffect(() => { if (steps && !step) done() }, [steps, step])
  if (!step) return null

  const next = async () => {
    setBusy(true)
    markStepSeen(step.id)
    await Promise.resolve(step.request()).catch(() => false)
    setBusy(false)
    setI(i + 1)
  }
  const c = (COPY[step.id] || (() => generatedCopy(step) || { icon: 'info', title: step.id, body: '', lines: [] }))()
  return <div className="narrow" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', minHeight: '78vh', textAlign: 'center' }}>
    <div style={{ fontSize: 54, display: 'flex', justifyContent: 'center', color: 'var(--acc-ink)' }}><Icon name={c.icon} /></div>
    <div className="dim small" style={{ marginTop: 12, textTransform: 'uppercase', letterSpacing: '.06em' }}>{t('One quick thing')}</div>
    <h1 className="t-large" style={{ fontWeight: 700, margin: '6px 0 10px' }}>{c.title}</h1>
    <div className="muted" style={{ lineHeight: 1.5, marginBottom: 18 }}>{c.body}</div>
    <div style={{ display: 'grid', gap: 8, marginBottom: 28, textAlign: 'start' }}>
      {c.lines.map(l => <div key={l} className="row" style={{ gap: 10 }}><span style={{ color: 'var(--green)' }}><Icon name="check" /></span><span className="small">{l}</span></div>)}
    </div>
    <Button variant="primary" disabled={busy} onClick={next}>{t('Continue')}</Button>
    <div className="dim small" style={{ marginTop: 18, lineHeight: 1.5 }}>{c.foot || t('You can change it anytime in your phone’s settings.')}</div>
  </div>
}
