import { useEffect, useRef } from 'react'

/** Shows the 3D ward inside an element once `ready` is true. Without 3D support the page simply stays without it. */
export function useHospital(ready, labels) {
  const holder = useRef(null)
  const engine = useRef(null)
  useEffect(() => {
    if (!ready) return undefined
    let stopped = false
    import('../components/hospital3d').then(({ createHospital }) => {
      if (stopped) return
      engine.current = createHospital(holder.current, { labels: labels?.current, reduced: window.matchMedia('(prefers-reduced-motion: reduce)').matches })
      window.dispatchEvent(new Event('scroll'))
    }).catch((e) => console.warn('The 3D ward could not be shown:', e.message))
    return () => { stopped = true; engine.current?.dispose(); engine.current = null }
  }, [ready, labels])
  return { holder, engine }
}
