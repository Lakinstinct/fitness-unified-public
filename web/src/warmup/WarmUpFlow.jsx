/**
 * React wrapper for the warm-up flow. The component itself is framework-free
 * (warmup.js); this file only mounts it and cleans it up.
 *
 *   import lottie from 'lottie-web';
 *   import { WarmUpFlow } from './warmup/WarmUpFlow.jsx';
 *
 *   <WarmUpFlow lottie={lottie} basePath="/warmup/assets/" theme="auto" />
 */
import { useEffect, useRef } from 'react';
import { mountWarmUpFlow, WARMUP_ITEMS } from './warmup.js';
import './warmup.css';

export function WarmUpFlow({
  lottie,
  basePath = '/warmup/assets/',
  items = WARMUP_ITEMS,
  title,
  subtitle,
  theme = 'auto',
  onPlay,
}) {
  const host = useRef(null);
  const flow = useRef(null);

  useEffect(() => {
    if (!host.current || !lottie) return undefined;
    flow.current = mountWarmUpFlow(host.current, { lottie, basePath, items, title, subtitle, theme, onPlay });
    return () => {
      if (flow.current) flow.current.destroy();
      flow.current = null;
    };
  }, [lottie, basePath, items, title, subtitle, theme, onPlay]);

  return <div ref={host} />;
}

export default WarmUpFlow;
