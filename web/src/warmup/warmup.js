/**
 * Warm-up flow — warmup.js
 *
 * Eight free LottieFiles animations by Dinh Bui Xuan, ranked for a warm-up
 * sequence. Framework-free: hand it lottie-web and a container, get a list of
 * cards back with a play state each. A React wrapper is in WarmUpFlow.jsx.
 *
 *   import lottie from 'lottie-web';
 *   import { mountWarmUpFlow } from './warmup.js';
 *   import './warmup.css';
 *
 *   const flow = mountWarmUpFlow(document.querySelector('#warmup'), {
 *     lottie,
 *     basePath: '/warmup/assets/',
 *   });
 *   // later
 *   flow.destroy();
 *
 * Every asset is "Free to use under the Lottie Simple License"
 * (https://lottiefiles.com/page/license): commercial use allowed, attribution
 * not required. Each file here is the plain Lottie JSON taken from the
 * dotLottie, with its raster assets inlined as data URIs and the baked #f5f5f5
 * card hidden (bgRemoved). See ATTRIBUTION.md.
 */

/** Ranked for a warm-up then stretch sequence. `file` is relative to basePath. */
export const WARMUP_ITEMS = [
  { key: 'walking-hip-opener', name: 'Hip opener',       file: 'walking-hip-opener.json', duration: 4.67,  artboard: [1080, 1080], bgRemoved: false },
  { key: 'jumping-jack',       name: 'Jumping jacks',    file: 'jumping-jack.json',       duration: 1.0,   artboard: [720, 720],   bgRemoved: true },
  { key: 'squat-reach',        name: 'Squat reach',      file: 'squat-reach.json',        duration: 4.84,  artboard: [720, 720],   bgRemoved: true },
  { key: 'lunge',              name: 'Lunge',            file: 'lunge.json',              duration: 6.0,   artboard: [720, 720],   bgRemoved: true },
  { key: 'shoulder-stretch',   name: 'Shoulder stretch', file: 'shoulder-stretch.json',   duration: 6.8,   artboard: [720, 720],   bgRemoved: true },
  { key: 'inchworm',           name: 'Inchworm',         file: 'inchworm.json',           duration: 11.16, artboard: [720, 720],   bgRemoved: true },
  { key: 'cobra-stretch',      name: 'Cobra stretch',    file: 'cobra-stretch.json',      duration: 2.8,   artboard: [720, 720],   bgRemoved: true },
  { key: 'forearm-stretch',    name: 'Forearm stretch',  file: 'forearm-stretch.json',    duration: 10.87, artboard: [1080, 1080], bgRemoved: false },
];

const ICON_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M8 5.5v13a1 1 0 0 0 1.53.85l10-6.5a1 1 0 0 0 0-1.7l-10-6.5A1 1 0 0 0 8 5.5Z"/></svg>';
const ICON_PAUSE = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M8 5h3v14H8zM13 5h3v14h-3z"/></svg>';

/** "4.7s" — one decimal, no trailing .0 */
export function formatDuration(seconds) {
  const s = Math.round(seconds * 10) / 10;
  return Number.isInteger(s) ? `${s}s` : `${s.toFixed(1)}s`;
}

const REDUCED = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/**
 * @param {HTMLElement} root
 * @param {{
 *   lottie: any,
 *   basePath?: string,
 *   items?: typeof WARMUP_ITEMS,
 *   title?: string,
 *   subtitle?: string,
 *   theme?: 'auto' | 'light' | 'dark',
 *   preload?: boolean,
 *   onPlay?: (item: object, index: number) => void,
 * }} options
 */
export function mountWarmUpFlow(root, options) {
  const {
    lottie,
    basePath = '/warmup/assets/',
    items = WARMUP_ITEMS,
    title = 'Warm-up',
    subtitle = 'Eight moves, in order',
    theme = 'auto',
    preload = false,
    onPlay = null,
  } = options || {};

  if (!root) throw new Error('mountWarmUpFlow: container element is required');
  if (!lottie) throw new Error('mountWarmUpFlow: pass lottie-web as options.lottie');

  root.classList.add('warmup');
  if (theme === 'light' || theme === 'dark') root.dataset.theme = theme;

  const header = document.createElement('div');
  header.className = 'warmup__head';
  header.innerHTML = `<div><h2 class="warmup__title"></h2><p class="warmup__sub"></p></div>`;
  header.querySelector('.warmup__title').textContent = title;
  header.querySelector('.warmup__sub').textContent = subtitle;

  const list = document.createElement('ol');
  list.className = 'warmup__list';

  const entries = items.map((item, index) => {
    const li = document.createElement('li');
    li.className = 'warmup__item';
    li.dataset.key = item.key;
    li.dataset.loaded = 'false';
    li.dataset.playing = 'false';

    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'warmup__card';
    card.setAttribute('aria-pressed', 'false');
    card.setAttribute('aria-label', `${item.name}, ${formatDuration(item.duration)}, play`);
    card.innerHTML = `
      <div class="warmup__stage"><div class="warmup__canvas"></div><span class="warmup__glyph">${ICON_PLAY}</span></div>
      <div class="warmup__meta"><span class="warmup__name"></span><span class="warmup__dur"></span></div>`;
    card.querySelector('.warmup__name').textContent = item.name;
    card.querySelector('.warmup__dur').textContent = formatDuration(item.duration);

    li.appendChild(card);
    list.appendChild(li);

    return { item, index, li, card, anim: null, loading: null, playing: false };
  });

  const note = document.createElement('p');
  note.className = 'warmup__note';
  note.textContent = REDUCED()
    ? 'Animations start paused. Tap a move to play it.'
    : 'Tap a move to play it. One plays at a time.';

  root.replaceChildren(header, list, note);

  let active = null;

  function paint(entry) {
    const playing = entry.playing;
    entry.li.dataset.playing = String(playing);
    entry.card.setAttribute('aria-pressed', String(playing));
    entry.card.setAttribute('aria-label', `${entry.item.name}, ${formatDuration(entry.item.duration)}, ${playing ? 'pause' : 'play'}`);
    entry.card.querySelector('.warmup__glyph').innerHTML = playing ? ICON_PAUSE : ICON_PLAY;
  }

  function ensureLoaded(entry) {
    if (entry.anim) return Promise.resolve(entry.anim);
    if (entry.loading) return entry.loading;

    const source = entry.item.data
      ? Promise.resolve(entry.item.data)
      : fetch(basePath + (entry.item.file || `${entry.item.key}.json`), { cache: 'force-cache' })
          .then((res) => {
            if (!res.ok) throw new Error(`warmup: ${entry.item.file} -> HTTP ${res.status}`);
            return res.json();
          });

    entry.loading = source
      .then((animationData) => {
        const container = entry.card.querySelector('.warmup__canvas');
        const anim = lottie.loadAnimation({
          container,
          renderer: 'svg',
          loop: true,
          autoplay: false,
          animationData,
          rendererSettings: { preserveAspectRatio: 'xMidYMid meet' },
        });
        anim.addEventListener('DOMLoaded', () => {
          // park on a readable mid-pose so the tile is never blank
          anim.goToAndStop(Math.round((animationData.ip || 0) + ((animationData.op || 0) - (animationData.ip || 0)) * 0.45), true);
          entry.li.dataset.loaded = 'true';
        });
        entry.anim = anim;
        return anim;
      })
      .catch((err) => {
        entry.li.dataset.loaded = 'true';
        entry.card.setAttribute('aria-label', `${entry.item.name}: could not load`);
        entry.card.querySelector('.warmup__dur').textContent = 'unavailable';
        throw err;
      });

    return entry.loading;
  }

  function pause(entry) {
    if (!entry.playing) return;
    entry.playing = false;
    if (entry.anim) entry.anim.pause();
    paint(entry);
    if (active === entry) active = null;
  }

  function play(entry) {
    if (active && active !== entry) pause(active);
    ensureLoaded(entry)
      .then((anim) => {
        entry.playing = true;
        active = entry;
        anim.play();
        paint(entry);
        if (onPlay) onPlay(entry.item, entry.index);
      })
      .catch(() => {});
  }

  function toggle(entry) {
    if (entry.playing) pause(entry);
    else play(entry);
  }

  const onClicks = [];
  entries.forEach((entry) => {
    const handler = () => toggle(entry);
    entry.card.addEventListener('click', handler);
    onClicks.push([entry.card, handler]);
    paint(entry);
  });

  // Load a tile when it scrolls near the viewport, so off-screen moves cost nothing.
  let observer = null;
  if (typeof IntersectionObserver === 'function' && !preload) {
    observer = new IntersectionObserver(
      (records) => {
        records.forEach((record) => {
          if (!record.isIntersecting) return;
          const entry = entries.find((e) => e.li === record.target);
          if (entry) ensureLoaded(entry).catch(() => {});
          observer.unobserve(record.target);
        });
      },
      { rootMargin: '300px 0px' }
    );
    entries.forEach((entry) => observer.observe(entry.li));
  } else {
    entries.forEach((entry) => ensureLoaded(entry).catch(() => {}));
  }

  return {
    items,
    play: (key) => {
      const entry = entries.find((e) => e.item.key === key);
      if (entry) play(entry);
    },
    pauseAll: () => entries.forEach(pause),
    destroy() {
      if (observer) observer.disconnect();
      onClicks.forEach(([el, handler]) => el.removeEventListener('click', handler));
      entries.forEach((entry) => {
        if (entry.anim) entry.anim.destroy();
        entry.anim = null;
      });
      root.replaceChildren();
      root.classList.remove('warmup');
    },
  };
}

export default mountWarmUpFlow;
