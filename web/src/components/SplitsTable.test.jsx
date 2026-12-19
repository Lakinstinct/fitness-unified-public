// @vitest-environment happy-dom
// The splits table: one figure per column, and a column only when it has something to say.
import React, { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'
import SplitsTable from './SplitsTable.jsx'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root, host
const mount = el => { host = document.createElement('div'); document.body.appendChild(host); root = createRoot(host); act(() => root.render(el)) }
afterEach(() => { act(() => root?.unmount()); host?.remove() })

const table = (over = {}) => ({
  unit: 'km',
  strides_available: false,
  count: 2,
  fastest_index: 1,
  splits: [
    { index: 1, label: '1', metres: 1000, seconds: 240, pace_s_per_km: 240, elevation_gain_m: 12, elevation_loss_m: 3, average_hr: 141, strides: null },
    { index: 2, label: '+', metres: 300, seconds: 100, pace_s_per_km: 333.3, elevation_gain_m: 4, elevation_loss_m: 0, average_hr: 150, strides: null },
  ],
  ...over,
})

describe('SplitsTable', () => {
  it('prints each split once, with its own time and pace', () => {
    mount(<SplitsTable table={table()} />)
    const text = host.textContent
    expect(text).toContain('1 km')
    expect(text).toContain('Last 300 m')
    // The unit sits in the header once, not on every cell.
    expect(text).toContain('Pace /km')
    expect(text).toContain('4:00')
    expect(text).toContain('1:40')
    // Three honest 4:00s: the chart's fastest label, the split's time, and its pace. The old row
    // printed the same figure twice side by side with nothing to tell them apart.
    // Chart axis, time cell, pace cell: three honest places, none of them a repeat beside another.
    expect(text.match(/4:00/g)).toHaveLength(3)
  })

  it('drops the strides column when no parser records cadence', () => {
    mount(<SplitsTable table={table()} />)
    expect(host.textContent).not.toContain('Strides')
  })

  it('shows the strides column when the server has the numbers', () => {
    mount(<SplitsTable table={table({ strides_available: true, splits: table().splits.map(row => ({ ...row, strides: 84 })) })} />)
    expect(host.textContent).toContain('Strides')
  })

  it('drops the climb and heart-rate columns when the file carried neither', () => {
    mount(<SplitsTable table={table({ splits: table().splits.map(row => ({ ...row, elevation_gain_m: null, elevation_loss_m: null, average_hr: null })) })} />)
    expect(host.textContent).not.toContain('Climb')
    expect(host.textContent).not.toContain('Heart rate')
  })

  it('renders nothing at all when there are no splits', () => {
    mount(<SplitsTable table={{ unit: 'km', splits: [] }} />)
    expect(host.textContent).toBe('')
  })
})
