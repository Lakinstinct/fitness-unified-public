// The one popup, at the moment someone taps start.
//
// His instruction (16 Dec, refined): no popup while browsing, no popup at app open. A start
// asks; if something a start needs is missing, one popup names it and offers the matching
// setting, and the start he asked for runs when he comes back. Dismissing cancels it.
import { confirmSheet } from '../sheets.jsx'
import { t } from './i18n.js'
import { blockerCopy, openBlockerSettings, requestLocationPermission, startReadiness } from './location.js'

function ask(blocker, { native }) {
  const copy = blockerCopy(blocker, { native })
  return new Promise(resolve => {
    confirmSheet({
      title: copy.title,
      message: copy.text,
      confirmText: copy.action || t('Try again'),
      cancelText: t('Not now'),
      onConfirm: () => resolve('action'),
      onCancel: () => resolve('cancel'),
    })
  })
}

/**
 * Whether a start can go ahead, asking once when it cannot.
 *
 * `{ ok, readiness, blocker, prompted }`. `prompted` means the popup was shown, which is what a
 * screen needs to know to remember the start and run it when the app comes back.
 */
export async function ensureReady({ sensors = [], interactive = true, readiness = startReadiness } = {}) {
  const first = await readiness({ sensors })
  if (first.ready) return { ok: true, readiness: first, blocker: null, prompted: false }
  const blocker = first.blockers[0] || null
  if (!blocker || !interactive) return { ok: false, readiness: first, blocker, prompted: false }

  const choice = await ask(blocker, { native: first.native })
  if (choice !== 'action') return { ok: false, readiness: first, blocker, prompted: true }
  if (!first.native) await requestLocationPermission()
  else await openBlockerSettings(blocker)
  const after = await readiness({ sensors })
  return { ok: after.ready, readiness: after, blocker: after.blockers[0] || null, prompted: true }
}
