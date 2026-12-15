// A real WebAuthn ceremony against the merged backend, in a real browser.
//
// Chrome's virtual authenticator (CDP WebAuthn domain) stands in for a phone's
// fingerprint reader: it makes a credential, stores it, and signs an assertion
// with it. So this is not a mock of the server's side of the flow — the server
// verifies a genuine attestation and a genuine signature, and a wrong challenge
// or a replayed cid has to fail.
//
// Usage: node scripts/passkey-check.mjs [base]
import { chromium } from 'playwright'

const base = process.argv[2] || 'http://127.0.0.1:8090'
const name = `passkey${Math.random().toString(36).slice(2, 8)}`

const b64 = value => Uint8Array.from(Buffer.from(value.replace(/-/g, '+').replace(/_/g, '/'), 'base64'))
const unb64 = buffer =>
  Buffer.from(new Uint8Array(buffer)).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

const browser = await chromium.launch()
const context = await browser.newContext({ viewport: { width: 430, height: 932 } })
const page = await context.newPage()
const cdp = await context.newCDPSession(page)
await cdp.send('WebAuthn.enable')
const { authenticatorId } = await cdp.send('WebAuthn.addVirtualAuthenticator', {
  options: {
    protocol: 'ctap2',
    transport: 'internal',
    hasResidentKey: true,
    hasUserVerification: true,
    isUserVerified: true,
    automaticPresenceSimulation: true,
  },
})

await page.goto(base, { waitUntil: 'networkidle' })

const result = await page.evaluate(async ({ name }) => {
  const b64 = value => Uint8Array.from(atob(value.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))
  const unb64 = buffer =>
    btoa(String.fromCharCode(...new Uint8Array(buffer))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  const post = async (path, body) => {
    const response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    })
    return { status: response.status, body: await response.json().catch(() => null) }
  }

  // ---- register
  const optionsAnswer = await post('/api/register/options', { name })
  if (optionsAnswer.status !== 200) return { step: 'register/options', answer: optionsAnswer }
  const options = optionsAnswer.body.options
  options.challenge = b64(options.challenge)
  options.user.id = b64(options.user.id)
  const created = await navigator.credentials.create({ publicKey: options })
  const registration = {
    id: created.id,
    rawId: unb64(created.rawId),
    type: created.type,
    response: {
      clientDataJSON: unb64(created.response.clientDataJSON),
      attestationObject: unb64(created.response.attestationObject),
      transports: created.response.getTransports ? created.response.getTransports() : ['internal'],
    },
    clientExtensionResults: created.getClientExtensionResults(),
  }
  const registered = await post('/api/register/verify', { cid: optionsAnswer.body.cid, credential: registration })
  if (registered.status !== 200) return { step: 'register/verify', answer: registered }

  // A spent cid is refused: the same answer replayed must not sign in twice.
  const replay = await post('/api/register/verify', { cid: optionsAnswer.body.cid, credential: registration })

  // ---- sign out, then sign in with the passkey alone
  await fetch('/api/logout', { method: 'POST' })
  const loginOptions = await post('/api/login/options')
  const authOptions = loginOptions.body.options
  authOptions.challenge = b64(authOptions.challenge)
  const assertion = await navigator.credentials.get({ publicKey: authOptions })
  const answer = {
    id: assertion.id,
    rawId: unb64(assertion.rawId),
    type: assertion.type,
    response: {
      clientDataJSON: unb64(assertion.response.clientDataJSON),
      authenticatorData: unb64(assertion.response.authenticatorData),
      signature: unb64(assertion.response.signature),
      userHandle: assertion.response.userHandle ? unb64(assertion.response.userHandle) : null,
    },
    clientExtensionResults: assertion.getClientExtensionResults(),
  }
  const signedIn = await post('/api/login/verify', { cid: loginOptions.body.cid, credential: answer })
  const me = await fetch('/api/me').then(r => (r.ok ? r.json() : null))
  const passkeys = await fetch('/api/account/passkeys').then(r => (r.ok ? r.json() : null))

  // ---- a challenge that was never issued must not verify
  const forged = await post('/api/login/verify', { cid: 'not-a-real-cid', credential: answer })

  return {
    step: 'done',
    registered: registered.status,
    user: registered.body?.user?.name,
    replay: replay.status,
    signedIn: signedIn.status,
    signedInAs: signedIn.body?.user?.name,
    meAfterPasskey: me?.user?.name ?? null,
    passkeys: passkeys?.passkeys?.length ?? null,
    passwordSet: passkeys?.password ?? null,
    forged: forged.status,
  }
}, { name })

console.log(JSON.stringify({ name, ...result }, null, 2))
await browser.close()
