// One quiet check at app open: is this phone giving us a location, and if not, ask once.
//
// His instruction (16 Dec): detect location being off and offer to turn it on, instead of
// failing silently or blocking. So this asks once per session, never again, and never blocks
// anything: a page that does not need a fix is unaffected, and a page that does (Record) asks
// its own question when it needs one. Silent on the web, where the browser answers at the
// moment of use and a popup on every visit would be noise.
import { useEffect } from 'react'
import { MOBILE } from '../lib/mobile.js'
import { ensureLocation } from '../lib/location-prompt.js'

const KEY = 'fu.location.asked'

export default function LocationCheck() {
  useEffect(() => {
    if (!MOBILE) return
    let asked = null
    try {
      asked = globalThis.sessionStorage?.getItem(KEY)
    } catch {
      asked = null
    }
    if (asked) return
    let gone = false
    ;(async () => {
      const answer = await ensureLocation().catch(() => null)
      if (gone || !answer?.prompted) return
      try {
        globalThis.sessionStorage?.setItem(KEY, '1')
      } catch {
        /* private mode: one extra ask is harmless */
      }
    })()
    return () => {
      gone = true
    }
  }, [])
  return null
}
