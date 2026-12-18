import { useMemo } from 'react'
import { t } from '../lib/i18n.js'
import { routeGeometry } from '../lib/route-graphic.js'

/**
 * The route an activity covered, drawn as one inline SVG.
 *
 * Not a map: no tiles, no Leaflet, no request. The positions are the ones the
 * screen has already fetched (`latlng`), the geometry is a few dozen lines of
 * arithmetic, and the result is one element that follows the theme on its own
 * because the stroke is `currentColor` and the end dot is the accent. That is
 * what makes it work in a share card, in the Android webview, and offline.
 *
 * `points` takes the stream as stored, `[[lat, lon], ...]`, or the output of
 * `trackOf`; anything that is not a position is dropped. An activity with no
 * route (a strength session, a treadmill run) renders nothing at all, so the
 * caller does not have to check first.
 */
export default function ActivityRoute({ points, className = '', label }) {
  const geometry = useMemo(() => routeGeometry(points), [points])
  if (!geometry) return null

  // The dot is sized in canvas units, so it stays proportional to the drawing
  // rather than to the card it happens to sit in.
  const radius = Math.max(2, geometry.width * 0.012)

  return (
    <svg
      className={className ? `fu-route ${className}` : 'fu-route'}
      viewBox={geometry.viewBox}
      role="img"
      aria-label={label || t('The route this activity covered')}
      preserveAspectRatio="xMidYMid meet"
    >
      {geometry.paths.map((d, index) => (
        <path key={index} d={d} />
      ))}
      <circle className="fu-route-end" cx={geometry.end[0]} cy={geometry.end[1]} r={radius} />
    </svg>
  )
}
