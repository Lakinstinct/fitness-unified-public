import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { t } from '../lib/i18n.js'
import { WarmUpFlow } from '../warmup/WarmUpFlow.jsx'

// The warm-up flow (src/warmup/; the eight Lottie files and their manifest live in
// public/warmup/assets/): moves ranked for a warm-up, one playing at a time. Home -> Warm-up.
// lottie-web is not one of the app's dependencies, so the build the flow was delivered with
// (public/warmup/lottie.min.js) is fetched the first time this screen opens, not at start-up.

let lottiePromise = null
function loadLottie() {
  if (typeof window !== 'undefined' && window.lottie) return Promise.resolve(window.lottie)
  if (lottiePromise) return lottiePromise
  lottiePromise = new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = `${import.meta.env.BASE_URL}warmup/lottie.min.js`
    s.async = true
    s.onload = () => (window.lottie ? resolve(window.lottie) : reject(new Error('lottie did not load')))
    s.onerror = () => reject(new Error('lottie did not load'))
    document.head.appendChild(s)
  })
  return lottiePromise
}

export default function Warmup() {
  const nav = useNavigate()
  const [lottie, setLottie] = useState(typeof window !== 'undefined' ? window.lottie || null : null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (lottie) return undefined
    let live = true
    loadLottie().then(l => { if (live) setLottie(l) }).catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [lottie])
  const basePath = `${import.meta.env.BASE_URL}warmup/assets/`
  return <>
    <div className="hdr"><button className="iconbtn" data-back="/home" onClick={() => nav('/home')} aria-label={t('Home')}><Icon name="chevronLeft" /></button>
      <div style={{ flex: 1, marginInlineStart: 12 }}><h1>{t('Warm-up')}</h1></div></div>
    <div className="fu-warmup">
      {failed
        ? <div className="card"><div className="lbl2">{t('The animations did not load. Check your connection and try again.')}</div></div>
        : lottie
          ? <WarmUpFlow lottie={lottie} basePath={basePath} />
          : <div className="card"><div className="lbl2">{t('Loading the animations…')}</div></div>}
    </div>
  </>
}
