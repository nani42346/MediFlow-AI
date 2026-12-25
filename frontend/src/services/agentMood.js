import { useSyncExternalStore } from 'react'

/**
 * What the moving agent acts out: { mood: 'idle' | 'think' | 'work' | 'done' | 'check' | 'failed', text }.
 * The real checks take milliseconds, so the steps are played one at a time, each long enough to see.
 * The result never waits: when the answer is on the page, the steps that are left are skipped.
 */
const IDLE = { mood: 'idle', text: '' }
export const THINKING = { mood: 'think', text: 'Reading your question and making the plan.' }
const HOLD = 900        // how long one step stays, in ms
const LAST = 8000        // how long the result stays
const isEnd = (step) => ['done', 'check', 'failed'].includes(step?.mood)

let current = IDLE
let run = { id: null, script: [], at: -1 }
let timer = null
const listeners = new Set()

function show(step) {
  if (step.mood === current.mood && step.text === current.text) return
  current = step
  listeners.forEach((f) => f())
}

function advance() {
  timer = null
  const last = run.script.length - 1
  if (run.at >= last) return                                   // wait for the next event
  run.at = isEnd(run.script[last]) ? last : run.at + 1
  show(run.script[run.at])
  timer = isEnd(current) ? setTimeout(() => { timer = null; show(IDLE) }, LAST) : setTimeout(advance, HOLD)
}

function reset(step) {
  clearTimeout(timer)
  timer = null
  run = { id: null, script: [], at: -1 }
  show(step)
}
export const restAgent = () => reset(IDLE)
export const startThinking = () => reset(THINKING)

/** Play the steps of one investigation. Call it again with a longer list as events arrive. */
export function followInvestigation(id, script) {
  if (run.id !== id) { clearTimeout(timer); timer = null; run = { id, script: [], at: -1 } }
  run.script = script
  if (isEnd(script.at(-1)) && run.at < script.length - 1) { clearTimeout(timer); timer = null }
  if (!timer) advance()
}

const subscribe = (f) => { listeners.add(f); return () => listeners.delete(f) }
export const useAgentMood = () => useSyncExternalStore(subscribe, () => current)
