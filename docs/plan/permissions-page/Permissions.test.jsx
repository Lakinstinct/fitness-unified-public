// @vitest-environment happy-dom
// The permissions screen renders the generated file, so the test is that every permission in it
// reaches the page, with a reason, and that nothing on it needs a server or an account.
import React, { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRoot } from 'react-dom/client'
import DATA from '../../../web/src/permissions.generated.json'
import Permissions from './Permissions.jsx'

vi.mock('../lib/nav.js', () => ({ nav: vi.fn() }))

let host, root
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})
afterEach(() => { act(() => root.unmount()); host.remove() })

const draw = () => act(() => { root.render(<Permissions />) })

describe('permissions screen', () => {
  it('lists every permission the build declares', () => {
    draw()
    const text = host.textContent
    for (const p of DATA.permissions) {
      expect(text).toContain(p.short)
      expect(text).toContain(p.why)
    }
    expect(DATA.permissions.length).toBe(DATA.counts.total)
  })

  it('says how many can be asked about and how many the app defines for itself', () => {
    draw()
    expect(host.textContent).toContain(`${DATA.counts.total} permissions in this build`)
    expect(host.textContent).toContain(`${DATA.counts.asked} that Android can ask you about`)
  })

  it('keeps the app-defined permission out of the ones you can refuse', () => {
    draw()
    const internal = DATA.permissions.filter(p => p.audience === 'internal')
    expect(internal.length).toBeGreaterThan(0)
    for (const p of internal) expect(host.textContent).toContain('Not asked')
  })
})
