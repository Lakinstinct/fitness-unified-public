// @vitest-environment happy-dom
// Settings → Trainer & gym, the member's side (docs/TRAINERS.md). The screen is openGym's own;
// what this pins is that it wires to the routes the backend actually serves and that a suggestion,
// an undo row and a connection all reach the page in the member's words.
import React, { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import MyTrainer from './MyTrainer.jsx'
import { useUI } from '../store/useUI.js'

const SHARING = {
  leadMode: 'row',
  consent: { v: 3, hash: 'h', text: 'You are letting this trainer see what you mark here.' },
  gyms: [],
  connections: [{
    id: 'g1', kind: 'trainer', status: 'active', since: '2026-12-01T09:00:00Z',
    scopes: { metrics: 'view', workouts: 'apply' }, trainer: { id: 't1', name: 'Marco' }, gym: null, lead: null,
  }],
}
const INBOX = {
  unseen: 0,
  items: [{ id: 'i1', kind: 'suggest', status: 'open', at: '2026-12-14T10:00:00Z', from: { id: 't1', name: 'Marco' },
    summary: [{ kind: 'routine.put', isNew: true, name: 'Full body' }], message: 'Try this for three weeks.' }],
  undo: [{ id: 'u1', at: '2026-12-13T10:00:00Z', by: { id: 't1', name: 'Marco' }, accepted: false,
    summary: [{ kind: 'bodyweight.put', w: 68.1, d: '12 Dec' }], canUndo: true }],
}

vi.mock('../lib/api.js', () => ({
  api: vi.fn(async path => {
    if (path === '/api/sharing') return SHARING
    if (path.startsWith('/api/sharing/log')) return { log: [] }
    if (path === '/api/sharing/inbox') return INBOX
    return {}
  }),
  apiBlob: vi.fn(),
}))

globalThis.IS_REACT_ACT_ENVIRONMENT = true
let host, root

beforeEach(() => {
  useUI.setState({ sheets: [], toast: vi.fn() })
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})

afterEach(() => { act(() => root.unmount()); host.remove() })

const render = async () => {
  await act(async () => root.render(<MemoryRouter><MyTrainer /></MemoryRouter>))
  await act(async () => {})
  return host.textContent
}

it('shows a connection with what it may do, in the member\'s words', async () => {
  const text = await render()
  expect(text).toContain('Marco')
  expect(text).toContain('Connected since')
  // The share line answers "what do they see" without a tap: see Key numbers, change Workouts.
  expect(text).toContain('Key numbers')
  expect(text).toContain('Workouts')
})

it('offers the suggestion with a way to take it, and the undo row for a change', async () => {
  const text = await render()
  expect(text).toContain('Marco suggests')
  expect(text).toContain('New routine: Full body')
  expect(text).toContain('Take it')
  expect(text).toContain('No thanks')
  expect(text).toContain('Weigh-in: 68.1 kg on 12 Dec')
  expect(text).toContain('Undo')
})

it('offers to show what the trainer sees, and to disconnect', async () => {
  const text = await render()
  expect(text).toContain('See what Marco sees')
  expect(text).toContain('Disconnect')
  // Nothing is shared until the member says yes, so the code field is the way in.
  expect(text).toContain('Trainer or gym code')
})
