import { useCallback, useEffect, useRef, useState } from 'react'
import { API_BASE, get, post, readError } from '../services/api'
import { AGENTS, checkName } from '../services/format'
import { THINKING } from '../services/agentMood'
import { useApp } from './AppContext'

/** Runs or opens one investigation. Live progress uses Server-Sent Events and falls back to polling. */
export function useInvestigation(id) {
  const { user, scope, refresh } = useApp()
  const [detail, setDetail] = useState(null)
  const [events, setEvents] = useState([])
  const [error, setError] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)
  const lastId = useRef(0)

  const reload = useCallback(() => setReloadKey((n) => n + 1), [])

  useEffect(() => {
    if (!id) { setDetail(null); setEvents([]); setError(null); return undefined }
    let stopped = false
    let source
    let timer
    lastId.current = 0
    const add = (list) => {
      const fresh = list.filter((e) => e.id > lastId.current)
      if (!fresh.length) return false
      lastId.current = fresh.at(-1).id
      setEvents((old) => [...old, ...fresh])
      return fresh.some((e) => e.event === 'finished')
    }
    const load = () => get(`/api/investigations/${id}`).then((d) => {
      if (stopped) return null
      setDetail(d); setEvents(d.events); setError(null)
      lastId.current = d.events.at(-1)?.id ?? 0
      return d
    })
    const finish = () => { source?.close(); clearTimeout(timer); if (!stopped) load().then(refresh).catch((e) => setError(readError(e))) }
    const poll = () => {
      if (stopped) return
      get(`/api/investigations/${id}/events`, { format: 'json', after: lastId.current })
        .then((list) => { if (!stopped) { if (add(list)) finish(); else timer = setTimeout(poll, 1000) } })
        .catch((e) => { if (!stopped) { setError(readError(e)); timer = setTimeout(poll, 3000) } })
    }
    load().then((d) => {
      if (!d || d.status !== 'Running') return
      source = new EventSource(`${API_BASE}/api/investigations/${id}/events?after=${lastId.current}`)
      source.onmessage = (m) => { if (!stopped && add([JSON.parse(m.data)])) finish() }
      source.onerror = () => { source.close(); poll() }
    }).catch((e) => { if (!stopped) setError(readError(e)) })
    return () => { stopped = true; source?.close(); clearTimeout(timer) }
  }, [id, reloadKey, refresh])

  const start = useCallback((question, hospital = scope.hospital_id) => post('/api/investigations', { question, hospital_id: hospital || null, requested_by: user.name }).then((r) => r.investigation_id), [scope.hospital_id, user.name])
  return { detail: detail?.investigation_id === id ? detail : null, events: id ? events : [], error, reload, start }
}

/** Work out each agent's state from the stored events. */
export function agentStates(events, detail) {
  const planned = events.find((e) => e.event === 'plan')?.payload.selected_agents
  const finished = events.find((e) => e.event === 'finished')
  const last = (agent) => events.filter((e) => e.agent === agent && ['status', 'validation'].includes(e.event)).at(-1)?.status
  const state = {}
  for (const a of ['bed_flow_agent', 'staffing_agent', 'policy_agent']) state[a] = last(a) ?? (planned && !planned.includes(a) ? 'skipped' : finished ? 'skipped' : 'waiting')
  state.validation_engine = last('validation_engine') ?? (finished || (planned && !planned.length) ? 'skipped' : 'waiting')
  state.supervisor = !events.length && !detail ? 'waiting' : finished ? (finished.status === 'failed' ? 'failed' : detail?.status === 'Needs Review' ? 'needs_review' : 'completed') : detail?.status === 'Failed' ? 'failed' : events.length ? 'running' : 'waiting'
  return state
}

/** The steps the moving agent acts out, in order, from the stored events. */
export function agentScript(events, detail, states) {
  const steps = [THINKING]
  const add = (mood, text) => { if (!steps.some((s) => s.text === text)) steps.push({ mood, text }) }
  for (const e of events) {
    if (e.event === 'tool_started') add('work', `${AGENTS[e.agent]}: ${checkName(e.payload.tool)}`)
    if (e.agent === 'validation_engine') add('work', 'Validation Engine: Checking the evidence')
  }
  if (detail?.status === 'Running') return steps      // the result is acted out when the answer is on the page
  if (states.supervisor === 'failed') add('failed', 'The investigation stopped.')
  else if (states.supervisor === 'needs_review') add('check', 'The answer is ready. Some things need your check.')
  else if (states.supervisor === 'completed') add('done', 'Done. Your answer is ready.')
  return steps
}
