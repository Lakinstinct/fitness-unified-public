// The phone's session, tested where it can be: the address rules, the PKCE pair,
// and the honest answers on a browser, which has no secure storage and therefore
// must never hold a token.
import { describe, expect, it, vi } from 'vitest'
import { normaliseAddress, pkcePair, sessionSupported, hasSession, readAddress } from './mobile-session.js'

describe('normaliseAddress', () => {
  it('defaults to https and drops a trailing slash', () => {
    expect(normaliseAddress('gym.example.com')).toEqual({ base: 'https://gym.example.com', insecure: false })
    expect(normaliseAddress('https://gym.example.com/')).toEqual({ base: 'https://gym.example.com', insecure: false })
    expect(normaliseAddress('  https://gym.example.com/fu/  ')).toEqual({ base: 'https://gym.example.com/fu', insecure: false })
  })

  it('accepts plain http but marks it insecure, because the tokens travel in the clear', () => {
    expect(normaliseAddress('http://192.168.1.10:8080')).toEqual({ base: 'http://192.168.1.10:8080', insecure: true })
  })

  it('refuses what is not an address', () => {
    expect(normaliseAddress('')).toBeNull()
    expect(normaliseAddress('   ')).toBeNull()
    expect(normaliseAddress('not a host')).toBeNull()
    expect(normaliseAddress('ftp://gym.example.com')).not.toBeNull() // treated as a host name, then https
  })
})

describe('pkcePair', () => {
  it('makes a verifier RFC 7636 accepts and a matching S256 challenge', async () => {
    const { verifier, challenge } = await pkcePair()
    expect(verifier).toHaveLength(64)
    expect(verifier).toMatch(/^[A-Za-z0-9\-._~]{43,128}$/)
    expect(challenge).toMatch(/^[A-Za-z0-9\-_]+$/)
    expect(challenge).not.toContain('=')

    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))
    const expected = btoa(String.fromCharCode(...new Uint8Array(digest)))
      .replace(/\+/g, '-')
      .replace(/\//g, '_')
      .replace(/=+$/, '')
    expect(challenge).toBe(expected)
  })

  it('never repeats a verifier', async () => {
    const first = await pkcePair()
    const second = await pkcePair()
    expect(first.verifier).not.toBe(second.verifier)
  })
})

describe('on a browser', () => {
  it('reports that a phone session is not supported, and holds no token', async () => {
    // The browser path: no Capacitor, so no secure storage and no session.
    vi.doMock('@capacitor/core', () => ({ Capacitor: { isNativePlatform: () => false } }))
    expect(await sessionSupported()).toBe(false)
    expect(await hasSession()).toBe(false)
    // Nothing was written where a browser could leak it: the token store is only
    // ever secure storage, and there is none here.
    expect(readAddress()).toBeNull()
    vi.doUnmock('@capacitor/core')
  })
})
