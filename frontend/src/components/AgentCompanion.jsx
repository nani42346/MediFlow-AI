import { BrainCircuit, ChevronRight, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAgentMood } from '../services/agentMood'

/** One question the agent offers on each page. */
const QUESTIONS = {
  '/agents': 'What happens if emergency admissions rise by 30%?',
  '/overview': 'Why are emergency patients waiting when some beds are vacant?',
  '/bed-flow': 'Will beds be available tomorrow?',
  '/staffing': 'Do we have enough ICU nurses for the next shift?',
  '/policies': 'Which surge policy is approved?',
  '/inbox': 'What operational recommendations can reduce patient waiting time?',
  '/reports': 'What is causing discharge delays?',
}
const KEY = 'hcp.companion'

/** The moving agent in the corner. It acts out the investigation and offers a question on each page. */
export default function AgentCompanion() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { mood, text } = useAgentMood()
  const [hidden, setHidden] = useState(() => localStorage.getItem(KEY) === 'hidden')
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const host = useRef(null)
  const mover = useRef(null)
  const shadow = useRef(null)
  const agent = useRef(null)
  const latest = useRef(mood)
  latest.current = mood
  const busy = mood === 'think' || mood === 'work'

  useEffect(() => {
    if (hidden) return undefined
    let gone = false
    import('./agent3d').then(({ createAgent }) => {
      if (gone) return
      agent.current = createAgent(host.current, {
        still: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        onMove: (x, lift) => {
          if (mover.current) mover.current.style.transform = `translateX(${x}px)`
          if (shadow.current) shadow.current.style.transform = `scale(${1 - lift * 0.8})`
        },
      })
      if (latest.current !== 'idle') agent.current.setMood(latest.current)
    }).catch(() => { if (!gone) setFailed(true) })      // no WebGL: the app works the same without it
    return () => { gone = true; agent.current?.dispose(); agent.current = null }
  }, [hidden])

  useEffect(() => { agent.current?.setMood(mood) }, [mood])
  // Say hello on a new page, then close the bubble again.
  useEffect(() => {
    if (hidden || busy) return undefined
    const show = setTimeout(() => { setOpen(true); agent.current?.wave() }, 3600)
    const close = setTimeout(() => setOpen(false), 11000)
    return () => { clearTimeout(show); clearTimeout(close) }
  }, [pathname, hidden, busy])

  const hide = (value) => { localStorage.setItem(KEY, value ? 'hidden' : 'shown'); setHidden(value); setOpen(false) }
  if (failed) return null
  if (hidden) return <button type="button" onClick={() => hide(false)} aria-label="Show the agent" title="Show the agent" className="orb fixed bottom-5 right-5 z-[25] flex h-11 w-11 items-center justify-center rounded-full text-navy-950"><BrainCircuit size={20} /></button>

  const question = QUESTIONS[pathname]
  const talking = Boolean(text) || open
  const asking = pathname === '/agents'
  // A click opens the Ask the agents page. On that page it only waves, so an open answer is not lost.
  const click = () => { agent.current?.wave(); if (asking) setOpen(!open); else { setOpen(false); navigate('/agents') } }
  return (
    <div className="pointer-events-none fixed bottom-2 right-2 z-[25] sm:right-4">
      {talking && (
        <div className="companion-bubble pointer-events-auto absolute bottom-full right-0 w-64 rounded-2xl bg-surface p-3.5 pr-9 text-[13px] leading-5 shadow-[0_18px_40px_-16px_rgba(31,22,89,0.55)] ring-1 ring-line">
          <p aria-live="polite" className="font-semibold">{text || 'Need a hand? You can ask me:'}</p>
          {!text && question && <button type="button" onClick={() => { setOpen(false); navigate('/agents', { state: { question } }) }} className="mt-1.5 flex items-center gap-1 text-left text-teal-brand hover:underline">{question}<ChevronRight size={14} className="shrink-0" /></button>}
          <button type="button" onClick={() => hide(true)} aria-label="Hide the agent" title="Hide the agent" className="absolute right-2 top-2 rounded-full p-1 text-muted hover:bg-slate-100"><X size={14} /></button>
        </div>
      )}
      <div ref={mover} className="relative will-change-transform">
        <span ref={shadow} aria-hidden="true" className="absolute inset-x-[24%] bottom-[5%] h-[9%] rounded-[50%] bg-navy-950/25 blur-[5px]" />
        <button type="button" onClick={click} aria-label={asking ? 'Talk to the agent' : 'Open Ask the agents'} title={asking ? undefined : 'Ask the agents'} className="pointer-events-auto relative block h-[124px] w-[108px] rounded-3xl sm:h-[156px] sm:w-[136px]"><span ref={host} className="block h-full w-full" /></button>
      </div>
    </div>
  )
}
