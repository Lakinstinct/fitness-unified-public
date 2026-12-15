// The phone's session with the merged server.
//
// The phone cannot use the web sign-in. The app runs inside a WebView at its own
// origin, so the web session lives in a cookie the app never sees and passkeys
// cannot work at all. The server has a mobile flow for exactly this (Endurain's
// own, docs/mobile/mobile-signin-spec.md):
//
//   POST /api/v1/auth/login            form-encoded, X-Client-Type: mobile,
//                                      code_challenge + S256 -> next_step: exchange
//   POST /api/v1/auth/sessions/{id}/tokens   code_verifier -> the token pair
//   POST /api/v1/auth/refresh          refresh token in the body
//
// What lives where, which the Android backup rules depend on:
//   - the access token: memory only, never written anywhere;
//   - the refresh token and the device id: secure storage, Android Keystore;
//   - the server address: ordinary storage, because an address is not a secret.
//
// A browser has no secure storage, so on the web this module reports that a phone
// session is not available rather than quietly keeping a token in localStorage.
// The web app has its own cookie session and does not need this.

const ADDRESS_KEY = 'fu.server.address'
const REFRESH_KEY = 'fu.session.refresh'
const DEVICE_KEY = 'fu.session.device'

// In memory only. A page reload on a phone signs in again with the refresh token.
let access = null
let accessExpiresAt = 0
let serverName = null

export class SessionError extends Error {
  constructor(code, message) {
    super(message || code)
    this.code = code
  }
}

/** Secure storage, or null where there is none (the browser). */
async function secureStorage() {
  try {
    const { Capacitor } = await import('@capacitor/core')
    if (!Capacitor.isNativePlatform()) return null
    const mod = await import('@aparajita/capacitor-secure-storage')
    return mod.SecureStorage || mod.default || null
  } catch {
    return null
  }
}

/** Whether this build can hold a phone session at all. */
export async function sessionSupported() {
  return (await secureStorage()) !== null
}

/**
 * A typed address, made into a base URL.
 *
 * `https://` is the default when no scheme is given. A plain `http://` address is
 * accepted, and `insecure` is true so the screen can say so: the tokens travel on
 * that connection in the clear.
 */
export function normaliseAddress(input) {
  const raw = String(input || '').trim()
  if (!raw) return null
  const withScheme = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`
  try {
    const url = new URL(withScheme)
    if (!url.hostname) return null
    return { base: url.origin + url.pathname.replace(/\/+$/, ''), insecure: url.protocol === 'http:' }
  } catch {
    return null
  }
}

export function readAddress() {
  try {
    const stored = localStorage.getItem(ADDRESS_KEY)
    return stored ? JSON.parse(stored) : null
  } catch {
    return null
  }
}

export function saveAddress(address) {
  try {
    localStorage.setItem(ADDRESS_KEY, JSON.stringify(address))
  } catch {
    /* a phone with no storage still signs in for this session */
  }
}

export function forgetAddress() {
  try {
    localStorage.removeItem(ADDRESS_KEY)
  } catch {
    /* nothing to do */
  }
}

async function readSecret(key) {
  const storage = await secureStorage()
  if (!storage) return null
  try {
    const value = await storage.get(key)
    return value ?? null
  } catch {
    return null
  }
}

async function writeSecret(key, value) {
  const storage = await secureStorage()
  if (!storage) throw new SessionError('no-secure-storage', 'This build has no secure storage for a session.')
  if (value === null || value === undefined) {
    await storage.remove(key).catch(() => {})
    return
  }
  await storage.set(key, String(value))
}

/**
 * Confirm an address answers like one of our servers.
 *
 * `/public/server-settings` is public and answered even during an upgrade, so it
 * is the check; `/about` then gives the name and version for the header. Anything
 * else (a proxy's login page, a 404, a different app) is one plain sentence.
 */
export async function connect(input) {
  const address = normaliseAddress(input)
  if (!address) throw new SessionError('bad-address', 'That is not an address.')
  const base = address.base
  let settings
  try {
    const response = await fetch(`${base}/api/v1/public/server-settings`, {
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) throw new Error(String(response.status))
    settings = await response.json()
  } catch {
    throw new SessionError('no-server', 'That address did not answer like this app’s server.')
  }
  let about = null
  try {
    const response = await fetch(`${base}/api/v1/about`, { headers: { Accept: 'application/json' } })
    if (response.ok) about = await response.json()
  } catch {
    /* the name is a nicety, not the connection */
  }
  serverName = about?.name || about?.app_name || null
  saveAddress(address)
  return { ...address, name: serverName, settings, about }
}

/** base64url without padding, which is what PKCE wants. */
const b64url = (bytes) =>
  btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '')

/** A verifier of 64 characters from the set RFC 7636 allows, and its S256 challenge. */
export async function pkcePair() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~'
  const bytes = crypto.getRandomValues(new Uint8Array(64))
  const verifier = [...bytes].map(b => alphabet[b % alphabet.length]).join('')
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))
  return { verifier, challenge: b64url(digest) }
}

async function deviceHeaders() {
  const device = await readSecret(DEVICE_KEY)
  return device ? { 'X-Device-Id': device } : {}
}

function base() {
  const stored = readAddress()
  if (!stored) throw new SessionError('no-server', 'Connect to a server first.')
  return stored.base
}

/**
 * Sign in, then exchange the pending session for a token pair.
 *
 * `next_step` decides what happens next. This build implements `exchange`; the
 * server never asks for another step today (no MFA and no forced password change
 * are configured), and if it ever does the screen says so plainly instead of
 * pretending it signed in.
 */
export async function signIn({ username, password }) {
  const origin = base()
  const { verifier, challenge } = await pkcePair()
  const form = new URLSearchParams({
    username,
    password,
    code_challenge: challenge,
    code_challenge_method: 'S256',
  })
  const response = await fetch(`${origin}/api/v1/auth/login`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
      'X-Client-Type': 'mobile',
      Accept: 'application/json',
      ...(await deviceHeaders()),
    },
    body: form,
  })
  if (response.status === 401) throw new SessionError('bad-credentials', 'That name and password do not match.')
  if (!response.ok) throw new SessionError('login-failed', 'The server refused the sign-in.')
  const answer = await response.json()

  if (answer.next_step === 'mfa' || answer.next_step === 'password_change') {
    throw new SessionError('step-unsupported', 'This server asks for a step this app does not have yet.')
  }
  if (answer.next_step !== 'exchange' || !answer.session_id) {
    throw new SessionError('step-unsupported', 'This server answered with a step this app does not know.')
  }

  const exchange = await fetch(`${origin}/api/v1/auth/sessions/${answer.session_id}/tokens`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Client-Type': 'mobile',
      Accept: 'application/json',
      ...(await deviceHeaders()),
    },
    body: JSON.stringify({ code_verifier: verifier }),
  })
  if (!exchange.ok) throw new SessionError('exchange-failed', 'The server did not finish the sign-in.')
  const tokens = await exchange.json()
  if (!tokens.access_token || !tokens.refresh_token) {
    throw new SessionError('exchange-failed', 'The server answered without tokens.')
  }
  access = tokens.access_token
  accessExpiresAt = Date.now() + (tokens.expires_in || 900) * 1000
  await writeSecret(REFRESH_KEY, tokens.refresh_token)
  if (tokens.device_id) await writeSecret(DEVICE_KEY, tokens.device_id)
  return { deviceId: tokens.device_id || (await readSecret(DEVICE_KEY)), expiresIn: tokens.expires_in }
}

/** Whether a refresh token is held, without touching the network. */
export async function hasSession() {
  return Boolean(await readSecret(REFRESH_KEY))
}

/** Renew the access token from the refresh token. */
export async function refreshSession() {
  const origin = base()
  const refresh = await readSecret(REFRESH_KEY)
  if (!refresh) throw new SessionError('session-ended', 'Sign in again.')
  const response = await fetch(`${origin}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Client-Type': 'mobile',
      Accept: 'application/json',
      ...(await deviceHeaders()),
    },
    body: JSON.stringify({ refresh_token: refresh }),
  })
  if (response.status === 401) {
    await signOut()
    throw new SessionError('session-ended', 'That session has ended. Sign in again.')
  }
  if (!response.ok) throw new SessionError('refresh-failed', 'The server did not renew the session.')
  const tokens = await response.json()
  access = tokens.access_token
  accessExpiresAt = Date.now() + (tokens.expires_in || 900) * 1000
  if (tokens.refresh_token) await writeSecret(REFRESH_KEY, tokens.refresh_token)
  if (tokens.device_id) await writeSecret(DEVICE_KEY, tokens.device_id)
  return tokens
}

export async function signOut() {
  access = null
  accessExpiresAt = 0
  await writeSecret(REFRESH_KEY, null)
}

/**
 * A request to the merged API, wherever the app is running.
 *
 * On the web the session is a cookie and the API is same-origin, so this is a
 * plain fetch. On the phone the API is on the configured server and the credential
 * is the access token, renewed once when it has expired or the server says the
 * token is no longer valid.
 */
export async function apiFetch(path, options = {}, retry = true) {
  const native = (await secureStorage()) !== null
  if (!native) {
    return fetch(path, { credentials: 'include', ...options })
  }
  const origin = base()
  const url = path.startsWith('http') ? path : `${origin}${path}`
  if (!access || Date.now() > accessExpiresAt - 30_000) {
    await refreshSession()
  }
  const headers = { ...(options.headers || {}) }
  if (access) headers.Authorization = `Bearer ${access}`
  const response = await fetch(url, { ...options, headers })
  if (response.status === 401 && retry) {
    const body = await response.clone().json().catch(() => ({}))
    const problem = String(body?.type || body?.detail || '')
    if (problem.includes('session-ended')) {
      await signOut()
      throw new SessionError('session-ended', 'That session has ended. Sign in again.')
    }
    await refreshSession()
    return apiFetch(path, options, false)
  }
  return response
}

/** Who is signed in on the phone, for the screen to show. */
export async function currentUser() {
  const response = await apiFetch('/api/v1/auth/me')
  if (!response.ok) return null
  return response.json()
}

/** The server this phone is pointed at, for the header. */
export function serverLabel() {
  const stored = readAddress()
  if (!stored) return null
  return serverName || stored.base.replace(/^https?:\/\//, '')
}
