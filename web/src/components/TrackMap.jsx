// The track an activity actually covered, on a map.
//
// Endurain's signature screen is the map; this is the honest 80% of it for an
// activity that carries positions: the line the GPS drew, a dot at each end, and the
// numbers underneath. No live tracking, no heading lock — that needs the recorder's
// foreground service and belongs on the record screen, not on a finished activity.
//
// Leaflet and OpenStreetMap tiles, loaded only when there is a track to draw, with
// the same tiles and the same offline guard openGym's own map uses
// (components/GymMap.jsx, lib/gym-places.js): an offline build draws the line on a
// plain card rather than reaching for tiles it cannot fetch.
import { useEffect, useRef } from 'react'
import { TILES } from '../lib/gym-places.js'
import { offlineBuild } from '../lib/build-caps.js'
import { t } from '../lib/i18n.js'

/**
 * The positions in a `latlng` stream, as [lat, lng], skipping a fix that is not one.
 *
 * The parsers store positions as pairs, so this takes either shape: a list of
 * [lat, lon] pairs (what gpx.py and fit.py write) or two parallel arrays, which is
 * what an imported file with separate fields produces.
 */
export function trackOf(values, lngValues) {
  const out = []
  if (!values) return out
  if (Array.isArray(lngValues)) {
    const length = Math.min(values.length, lngValues.length)
    for (let i = 0; i < length; i += 1) {
      const pair = [Number(values[i]), Number(lngValues[i])]
      if (usable(pair)) out.push(pair)
    }
    return out
  }
  for (const entry of values) {
    if (!Array.isArray(entry) || entry.length < 2) continue
    const pair = [Number(entry[0]), Number(entry[1])]
    if (usable(pair)) out.push(pair)
  }
  return out
}

const usable = ([lat, lon]) =>
  Number.isFinite(lat) &&
  Number.isFinite(lon) &&
  Math.abs(lat) <= 90 &&
  Math.abs(lon) <= 180 &&
  !(lat === 0 && lon === 0)

export default function TrackMap({ points, height = 220 }) {
  const host = useRef(null)

  useEffect(() => {
    if (!points || points.length < 2 || !host.current) return undefined
    let gone = false
    let map = null
    Promise.all([import('leaflet'), import('leaflet/dist/leaflet.css')]).then(([mod]) => {
      const L = mod.default || mod
      if (gone || !host.current) return
      map = L.map(host.current, { zoomControl: false, attributionControl: true, dragging: true, scrollWheelZoom: false })
      map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>')
      if (!offlineBuild()) {
        L.tileLayer(TILES.url, { maxZoom: TILES.maxZoom, attribution: TILES.attribution, className: 'gym-tiles' }).addTo(map)
      }
      const line = L.polyline(points, { weight: 4, color: '#39d353', opacity: 0.95 }).addTo(map)
      L.circleMarker(points[0], { radius: 5, color: '#39d353', fillOpacity: 1 }).addTo(map)
      L.circleMarker(points[points.length - 1], { radius: 5, color: '#ffffff', fillOpacity: 1 }).addTo(map)
      map.fitBounds(line.getBounds(), { padding: [16, 16] })
      // Leaflet measures its container when it is created; a card that was laid out
      // a frame later would otherwise draw half a map.
      setTimeout(() => map && map.invalidateSize(), 60)
    })
    return () => {
      gone = true
      if (map) map.remove()
    }
  }, [points])

  if (!points || points.length < 2) return null

  return (
    <div
      className="fu-track"
      style={{ position: 'relative', height, borderRadius: 16, overflow: 'hidden', marginBottom: 16 }}
    >
      <div ref={host} style={{ height: '100%', width: '100%' }} role="img" aria-label={t('The track this activity covered')} />
    </div>
  )
}
