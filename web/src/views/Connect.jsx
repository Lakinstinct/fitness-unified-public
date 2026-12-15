// Connect: the phone's two steps to a server - the address, then sign-in.
//
// Endurain's phone app has this pair of screens; openGym has no server login on
// the phone at all, because its phone app is local-first. The merged app keeps
// openGym's local mode untouched and adds this for the half of the product that
// lives on a server (activities, imports, health).
//
// Built from openGym's own parts - Row, Button, TextField, Icon, EmptyState and
// the `.hdr` header - so it reads as part of the app, and reachable only on a
// phone: the browser has a cookie session and does not need it.
//
// Rules this screen keeps, from docs/mobile/mobile-signin-spec.md:
//   - a plain http:// address is accepted but says plainly that it is not secure;
//   - an address that answers like something else is one sentence, not an error code;
//   - there is no passkey button and no "continue with passkey" anywhere on a phone;
//   - "use this phone only" stays visible, because that is openGym's own mode and
//     it must not disappear behind a login wall.
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { t } from '../lib/i18n.js'
import { Button, Row, TextField } from '../components/ui.jsx'
import Icon from '../components/Icon.jsx'
import EmptyState from '../components/EmptyState.jsx'
import {
  SessionError,
  connect,
  currentUser,
  hasSession,
  normaliseAddress,
  readAddress,
  sessionSupported,
  signIn,
  signOut,
} from '../lib/mobile-session.js'

export default function Connect() {
  const nav = useNavigate()
  const [supported, setSupported] = useState(null)
  const [step, setStep] = useState('address')
  const [address, setAddress] = useState(readAddress()?.base || '')
  const [server, setServer] = useState(null)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [user, setUser] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    ;(async () => {
      const ok = await sessionSupported()
      setSupported(ok)
      if (!ok) return
      if (await hasSession()) {
        try {
          setUser(await currentUser())
          setStep('signed-in')
        } catch {
          /* the token is stale: the address step is where to start */
        }
      }
    })()
  }, [])

  async function doConnect() {
    setBusy(true)
    setError(null)
    try {
      const answer = await connect(address)
      setServer(answer)
      setStep('sign-in')
    } catch (problem) {
      setError(problem instanceof SessionError ? problem.message : t('That address did not answer.'))
    } finally {
      setBusy(false)
    }
  }

  async function doSignIn() {
    setBusy(true)
    setError(null)
    try {
      await signIn({ username: name, password })
      setUser(await currentUser())
      setPassword('')
      setStep('signed-in')
    } catch (problem) {
      setError(problem instanceof SessionError ? problem.message : t('The sign-in did not finish.'))
    } finally {
      setBusy(false)
    }
  }

  async function doSignOut() {
    await signOut()
    setUser(null)
    setStep('sign-in')
  }

  const typed = normaliseAddress(address)

  return (
    <>
      <div className="hdr">
        <button className="iconbtn" onClick={() => nav('/settings')} aria-label={t('Settings')}>
          <Icon name="chevronLeft" />
        </button>
        <div style={{ flex: 1, marginInlineStart: 12 }}>
          <h1>{t('Server')}</h1>
          <div className="sub">{server?.name || readAddress()?.base?.replace(/^https?:\/\//, '') || t('This phone only')}</div>
        </div>
      </div>

      {supported === false && (
        <EmptyState
          icon="cloud"
          title={t('A server session needs the app')}
          text={t('This screen keeps a token in the phone’s secure storage, which a browser does not have. The browser signs in with a cookie instead.')}
        />
      )}

      {supported && error && (
        <div className="list" style={{ marginBottom: 16 }}>
          <Row icon="warning" title={error} />
        </div>
      )}

      {supported && step === 'address' && (
        <>
          <div className="list" style={{ marginBottom: 16 }}>
            <Row icon="cloud" title={t('The server this phone syncs with')}
              subtitle={t('An address, or a name on your own network')} />
          </div>
          <TextField
            value={address}
            onChange={event => setAddress(event.target.value)}
            placeholder="https://gym.example.com"
            autoCapitalize="none"
            autoCorrect="off"
            inputMode="url"
          />
          {typed?.insecure && (
            <div className="sub" style={{ color: 'var(--orange)', margin: '8px 0 16px' }}>
              {t('Not secure: this address is plain http, so the sign-in and its tokens travel unencrypted.')}
            </div>
          )}
          <Button variant="primary" onClick={doConnect} disabled={busy || !typed}>
            {busy ? t('Connecting…') : t('Connect')}
          </Button>
          <div style={{ marginTop: 16 }}>
            <Button onClick={() => nav('/home')}>{t('Use this phone only')}</Button>
          </div>
        </>
      )}

      {supported && step === 'sign-in' && (
        <>
          <div className="list" style={{ marginBottom: 16 }}>
            <Row icon="cloud" title={server?.name || t('Server')} subtitle={server?.base?.replace(/^https?:\/\//, '')} />
          </div>
          <TextField
            value={name}
            onChange={event => setName(event.target.value)}
            placeholder={t('Name')}
            autoCapitalize="none"
            autoCorrect="off"
          />
          <div style={{ height: 12 }} />
          <TextField
            type="password"
            value={password}
            onChange={event => setPassword(event.target.value)}
            placeholder={t('Password')}
          />
          <div style={{ marginTop: 16 }}>
            <Button variant="primary" onClick={doSignIn} disabled={busy || !name || !password}>
              {busy ? t('Signing in…') : t('Sign in')}
            </Button>
          </div>
          <div style={{ marginTop: 16 }}>
            <Button onClick={() => setStep('address')}>{t('Another address')}</Button>
          </div>
        </>
      )}

      {supported && step === 'signed-in' && (
        <>
          <div className="list">
            <Row
              icon="personCircle"
              title={user?.username || t('Signed in')}
              subtitle={server?.name || readAddress()?.base?.replace(/^https?:\/\//, '')}
              value={user?.email || undefined}
            />
            <Row
              icon="signOut"
              title={t('Sign out on this phone')}
              subtitle={t('The token is removed from secure storage')}
              accessory="chevron"
              onClick={doSignOut}
            />
          </div>
        </>
      )}
    </>
  )
}
