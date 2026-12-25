import { useCallback, useEffect, useRef, useState } from 'react'
import { get, readError } from '../services/api'
import { useApp } from './AppContext'

/** Load data and keep it fresh. Old data stays on screen while new data loads. */
export function useApi(url, params) {
  const { refreshTick, markUpdated } = useApp()
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const [manual, setManual] = useState(0)
  const key = url ? JSON.stringify([url, params]) : null
  const lastKey = useRef(null)

  useEffect(() => {
    if (!key) return undefined
    const [path, query] = JSON.parse(key)
    const controller = new AbortController()
    const changed = lastKey.current !== key
    lastKey.current = key
    setState((s) => ({ data: changed ? null : s.data, error: null, loading: true }))
    get(path, query, controller.signal)
      .then((data) => { setState({ data, error: null, loading: false }); markUpdated(true) })
      .catch((e) => {
        if (controller.signal.aborted) return
        setState((s) => ({ ...s, error: readError(e), loading: false }))
        markUpdated(Boolean(e.response && e.response.status < 500))
      })
    return () => controller.abort()
  }, [key, refreshTick, manual, markUpdated])

  return { ...state, reload: useCallback(() => setManual((n) => n + 1), []) }
}
