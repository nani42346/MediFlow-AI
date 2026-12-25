import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useState } from 'react'
import { get } from '../services/api'
import { ROLES } from '../services/roles'

const Context = createContext(null)
export const useApp = () => useContext(Context)

function useStored(key, initial) {
  const [value, setValue] = useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) ?? initial } catch { return initial }
  })
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* private window: keep in memory */ } }, [key, value])
  return [value, setValue]
}

export function AppProvider({ children }) {
  const [hospitals, setHospitals] = useState([])
  const [health, setHealth] = useState(null)
  const [scope, setScope] = useState({ hospital_id: '', unit_id: '' })
  const [roleId, setRoleId] = useStored('hcp.role', null)      // null: signed out
  const [interval, setRefreshInterval] = useStored('hcp.refresh', 30)
  const [theme, setTheme] = useStored('hcp.theme', 'light')
  const [refreshTick, setTick] = useState(0)
  const [connection, setConnection] = useState({ online: null, at: null })
  const [toasts, setToasts] = useState([])

  useLayoutEffect(() => {
    const root = document.documentElement
    root.classList.add('theme-switching') // no colour fades while every colour changes at once
    root.dataset.theme = theme
    void root.offsetHeight
    const t = setTimeout(() => root.classList.remove('theme-switching'), 50)
    return () => clearTimeout(t)
  }, [theme])

  const refresh = useCallback(() => setTick((n) => n + 1), [])
  const markUpdated = useCallback((online) => setConnection((c) => ({ online, at: online ? Date.now() : c.at })), [])
  const toast = useCallback((message, tone = 'success') => {
    const id = Math.random()
    setToasts((t) => [...t.slice(-3), { id, message, tone }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === 'error' ? 9000 : 5000)
  }, [])

  useEffect(() => {
    if (!interval) return undefined
    const t = setInterval(() => { if (!document.hidden) refresh() }, interval * 1000)
    return () => clearInterval(t)
  }, [interval, refresh])

  useEffect(() => {
    get('/api/health').then((h) => { setHealth(h); markUpdated(true) }).catch(() => { setHealth(null); markUpdated(false) })
    if (!hospitals.length) get('/api/hospitals').then(setHospitals).catch(() => {})
  }, [refreshTick, hospitals.length, markUpdated])

  const value = useMemo(() => ({
    hospitals, health, scope, setScope, user: ROLES.find((r) => r.id === roleId) ?? null, signIn: setRoleId, signOut: () => setRoleId(null), interval, setRefreshInterval, theme, setTheme,
    refreshTick, refresh, connection, markUpdated, toasts, toast, dismiss: (id) => setToasts((t) => t.filter((x) => x.id !== id)),
  }), [hospitals, health, scope, roleId, setRoleId, interval, setRefreshInterval, theme, setTheme, refreshTick, refresh, connection, markUpdated, toasts, toast])
  return <Context.Provider value={value}>{children}</Context.Provider>
}
