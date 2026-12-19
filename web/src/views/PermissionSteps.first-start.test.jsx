// @vitest-environment happy-dom
// The first-start screens: one per ask, in order, one Continue each. The words for the Android steps
// are generated from the permission catalogue, so the tests hold the two joints that can drift: a
// generated step with no check/request behind it, and a step with no words to show.
import React, { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRoot } from 'react-dom/client'
import DATA from '../permissions.generated.json'
import { STEPS } from '../lib/onboarding-perms.js'
import PermissionSteps from './PermissionSteps.jsx'

vi.mock('../store/useStore.js', () => ({ useStore: sel => sel({ finishPermSteps: () => {} }) }))
vi.mock('../components/ui.jsx', () => ({ Button: ({ children, variant, ...rest }) => <button {...rest}>{children}</button> }))

let host, root
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})
afterEach(() => { act(() => root.unmount()); host.remove() })

const generated = DATA.first_start.filter(s => s.copy !== 'component')
const draw = step => act(() => { root.render(<PermissionSteps steps={[step]} />) })

describe('first-start permission screens', () => {
  it('every generated screen has a check and a request behind it', () => {
    for (const s of generated) {
      const st = STEPS.find(x => x.id === s.id)
      expect(st, `${s.id} has words but no step in lib/onboarding-perms.js`).toBeTruthy()
      expect(typeof st.state).toBe('function')
      expect(typeof st.request).toBe('function')
    }
  })

  it('every Android step in the flow has words to show', () => {
    const ids = DATA.first_start.map(s => s.id)
    for (const st of STEPS) {
      if (st.id === 'appleHealth') continue // iPhone only, its copy is in the component
      expect(ids, `${st.id} would render with no words`).toContain(st.id)
    }
  })

  it('shows one screen at a time, with the reason and a single Continue', () => {
    for (const s of generated) {
      draw({ id: s.id, state: async () => 'prompt', request: async () => true })
      expect(host.textContent).toContain(s.title)
      expect(host.textContent).toContain(s.body)
      for (const line of s.lines) expect(host.textContent).toContain(line)
      const buttons = [...host.querySelectorAll('button')].map(b => b.textContent.trim())
      expect(buttons).toEqual(['Continue'])
    }
  })

  it('lists nothing up front: the second screen is not on the page until Continue', async () => {
    const [a, b] = generated
    act(() => { root.render(<PermissionSteps steps={[{ id: a.id, request: async () => true }, { id: b.id, request: async () => true }]} />) })
    expect(host.textContent).not.toContain(b.title)
    await act(async () => { host.querySelector('button').dispatchEvent(new MouseEvent('click', { bubbles: true })) })
    expect(host.textContent).toContain(b.title)
    expect(host.textContent).not.toContain(a.title)
  })
})
