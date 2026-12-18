// @vitest-environment happy-dom
import React, { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ActivityRoute from './ActivityRoute.jsx'

vi.mock('../lib/i18n.js', () => ({ t: value => value }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const ROUTE = [
  [12.9716, 77.5946],
  [12.9726, 77.5956],
  [12.9736, 77.5966],
]

let host
let root

beforeEach(() => {
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
})

afterEach(() => {
  act(() => root.unmount())
  host.remove()
})

const mount = element => act(() => root.render(element))

describe('ActivityRoute', () => {
  it('draws the route as one path and a dot at the end', () => {
    mount(<ActivityRoute points={ROUTE} />)

    const svg = host.querySelector('svg')
    expect(svg).not.toBeNull()
    expect(svg.classList.contains('fu-route')).toBe(true)
    expect(svg.getAttribute('viewBox')).toMatch(/^0 0 1000\.0 \d+\.\d$/)
    expect(svg.getAttribute('role')).toBe('img')
    expect(svg.querySelectorAll('path')).toHaveLength(1)
    expect(svg.querySelectorAll('.fu-route-end')).toHaveLength(1)
  })

  it('draws nothing for an activity with no route', () => {
    // A strength session, a treadmill run, or a file with no usable fix.
    mount(<ActivityRoute points={[]} />)
    expect(host.querySelector('svg')).toBeNull()

    mount(<ActivityRoute points={[[12.9716, 77.5946]]} />)
    expect(host.querySelector('svg')).toBeNull()

    mount(<ActivityRoute points={undefined} />)
    expect(host.querySelector('svg')).toBeNull()
  })

  it('splits the drawing where the recording paused', () => {
    mount(
      <ActivityRoute
        points={[
          [12.9716, 77.5946],
          [12.9726, 77.5956],
          [12.9736, 77.5966],
          [12.9936, 77.6166],
          [12.9946, 77.6176],
        ]}
      />,
    )
    expect(host.querySelectorAll('path')).toHaveLength(2)
  })

  it('names itself for a screen reader, and takes a name from the caller', () => {
    mount(<ActivityRoute points={ROUTE} />)
    expect(host.querySelector('svg').getAttribute('aria-label')).toBe(
      'The route this activity covered',
    )

    mount(<ActivityRoute points={ROUTE} label="Route of Morning run" />)
    expect(host.querySelector('svg').getAttribute('aria-label')).toBe('Route of Morning run')
  })

  it('keeps a class the caller adds', () => {
    mount(<ActivityRoute points={ROUTE} className="in-sheet" />)
    expect(host.querySelector('svg').classList.contains('fu-route')).toBe(true)
    expect(host.querySelector('svg').classList.contains('in-sheet')).toBe(true)
  })

  it('writes path data and nothing else into the document', () => {
    mount(<ActivityRoute points={[...ROUTE, [Number.NaN, 1], [0, 0]]} />)
    const d = host.querySelector('path').getAttribute('d')
    expect(d.startsWith('M ')).toBe(true)
    expect(d).not.toMatch(/NaN|Infinity|undefined/)
    expect(host.innerHTML).not.toContain('<script')
  })
})
