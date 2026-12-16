// @vitest-environment happy-dom
// /trainer, the trainer's dashboard (docs/TRAINERS.md). The screen is openGym's own; what this
// pins is that it wires to /api/trainer/members and reads the summary the backend sends: who needs
// attention, why, and the way in to assigning a routine.
import React, { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Trainer from './Trainer.jsx'
import { DEF, useStore } from '../store/useStore.js'
import { useUI } from '../store/useUI.js'

const LIST = {
  leads: [],
  members: [
    { grantId: 'g1', member: { id: 'u1', name: 'Ana Ribeiro' }, scopes: { metrics: 'view', workouts: 'view', plans: 'suggest' },
      summary: { lastWorkout: '2026-12-09', streak: 4, flags: [{ kind: 'inactive', days: 9 }, { kind: 'missed', n: 2 }] }, trainers: [] },
    { grantId: 'g2', member: { id: 'u2', name: 'Tom Blake' }, scopes: { metrics: 'view', workouts: 'view' },
      summary: { lastWorkout: '2026-12-15', streak: 12, flags: [{ kind: 'pr', n: 1 }] }, trainers: [] },
  ],
}

vi.mock('../lib/api.js', () => ({
  api: vi.fn(async path => {
    if (path.startsWith('/api/trainer/members')) return LIST
    if (path === '/api/trainer') throw Object.assign(new Error('no overview'), { data: {} })
    return {}
  }),
  apiBlob: vi.fn(),
}))

globalThis.IS_REACT_ACT_ENVIRONMENT = true
let host, root, original

beforeEach(() => {
  original = useStore.getState()
  const S = structuredClone(DEF)
  useStore.setState({ S, config: { trainers: { on: true, roles: { trainer: true, lead: false } } } })
  useUI.setState({ sheets: [], toast: vi.fn() })
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})

afterEach(() => { act(() => root.unmount()); host.remove(); useStore.setState(original) })

const render = async () => {
  await act(async () => root.render(
    <MemoryRouter initialEntries={['/trainer']}><Routes><Route path="/trainer" element={<Trainer />} /><Route path="/home" element={<div>home</div>} /></Routes></MemoryRouter>,
  ))
  await act(async () => {})
  return host.textContent
}

it('lists the members a trainer has, with who needs attention and why', async () => {
  const text = await render()
  expect(text).toContain('Ana Ribeiro')
  expect(text).toContain('Tom Blake')
  expect(text).toContain('Quiet for 9 days')
  expect(text).toContain('Missed 2 planned')
  expect(text).toContain('PR')
})

it('sends nobody to the dashboard when the server does not offer trainers', async () => {
  useStore.setState({ config: { trainers: { on: false } } })
  const text = await render()
  expect(text).not.toContain('Ana Ribeiro')
})
