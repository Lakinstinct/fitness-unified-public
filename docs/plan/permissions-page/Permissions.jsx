// PARKED, not shipped: see README.md in this folder. This is the full-list page, kept as an idea
// after he chose openGym's one-screen-per-permission flow at first start instead.
//
// What the app asks your phone for, on one page, in plain words.
//
// The list is not written here. `mobile/permissions/disclosure.py` reads the permission set out of
// the built Android manifest, pairs it with the reasons in `mobile/permissions/catalog.json`, and
// writes `data/permissions.generated.json`; the same file feeds docs/PERMISSIONS.md, the API
// endpoint and the repository copy. A permission added by a plugin or a library therefore appears
// here without anyone editing this screen, and the build fails if it has no reason written for it.
//
// Reachable without signing in, because the question "what does this ask my phone for" belongs to
// someone deciding whether to install it. The login screen links here, and so does Settings → About.
import { t } from '../../../web/src/lib/i18n.js'
import Icon from '../../../web/src/components/Icon.jsx'
import { nav } from '../../../web/src/lib/nav.js'
import DATA from '../../../web/src/permissions.generated.json'

const need = p => (p.audience === 'internal'
  ? t('Not asked')
  : p.need === 'required' ? t('Needed') : t('Optional'))

function Item({ p, first }) {
  return (
    <div style={{ padding: '13px 0', boxShadow: first ? undefined : `inset 0 var(--hair) 0 var(--sep)` }}>
      <div className="row between" style={{ alignItems: 'flex-start' }}>
        <div style={{ fontWeight: 600, lineHeight: 1.3 }}>{p.short}</div>
        <div className="dim small" style={{ flex: 'none', marginInlineStart: 12 }}>{need(p)}</div>
      </div>
      <div className="muted small" style={{ marginTop: 5, lineHeight: 1.45 }}>{p.why}</div>
      {p.prompts && p.if_refused && p.audience !== 'internal' && (
        <div className="dim small" style={{ marginTop: 5, lineHeight: 1.45 }}>{t('If you say no')}: {p.if_refused}</div>
      )}
      {p.android_note && <div className="dim small" style={{ marginTop: 5, lineHeight: 1.45 }}>{p.android_note}</div>}
    </div>
  )
}

export default function Permissions() {
  const c = DATA.counts
  return (
    <div className="narrow">
      <div className="hdr">
        <button className="iconbtn" data-back="/settings/about" onClick={() => nav('/settings/about')}
          aria-label={t('Back')}><Icon name="chevronLeft" /></button>
        <div style={{ flex: 1, marginInlineStart: 12 }}><h1>{t('Permissions')}</h1></div>
      </div>

      <div className="card">
        <div className="t-large">{t('What this app asks your phone for')}</div>
        <div className="muted small" style={{ marginTop: 8, lineHeight: 1.5 }}>
          {t('{0} permissions in this build: {1} that Android can ask you about, and {2} the app defines for itself.', c.total, c.asked, c.internal)}
        </div>
        <div className="muted small" style={{ marginTop: 8, lineHeight: 1.5 }}>
          {t('{0} are needed for the app to work and {1} you can refuse, with the app carrying on without that feature.', c.required, c.optional)}
        </div>
        <div className="dim small" style={{ marginTop: 10, lineHeight: 1.5 }}>{DATA.intro}</div>
      </div>

      {DATA.groups.map(g => (
        <section key={g.id} style={{ marginTop: 20 }}>
          <div className="dim small" style={{ textTransform: 'uppercase', letterSpacing: '.06em', margin: '0 4px 8px' }}>{g.title}</div>
          <div className="card" style={{ paddingTop: 2, paddingBottom: 2 }}>
            {g.items.map((p, i) => <Item key={p.id} p={p} first={i === 0} />)}
          </div>
        </section>
      ))}

      <div className="dim small" style={{ marginTop: 22, lineHeight: 1.5 }}>
        {t('This list is generated from the app you are running, not typed out by hand. The same file is in the repository, on this page and at /api/v1/permissions on your server.')}
      </div>
      <div className="dim small" style={{ marginTop: 8, marginBottom: 30, lineHeight: 1.5 }}>
        {t('Change any of them in Android settings, under Apps, Fitness Unified, Permissions.')}
      </div>
    </div>
  )
}
