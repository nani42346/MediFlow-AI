import { BedDouble, BrainCircuit, Check, ChevronRight, Loader2, ScrollText, ShieldCheck, UserCheck, Users, X } from 'lucide-react'
import { AGENT_JOBS, AGENTS, checkName, INTENTS, sentence } from '../services/format'
import { StatusBadge } from './ui'

const ICONS = { supervisor: BrainCircuit, bed_flow_agent: BedDouble, staffing_agent: Users, policy_agent: ScrollText, validation_engine: ShieldCheck }
const SPECIALISTS = ['bed_flow_agent', 'staffing_agent', 'policy_agent']
const EDGE = { running: 'border-blue-500 shadow-[0_0_0_3px_rgba(37,125,224,0.15)]', completed: 'border-emerald-500', failed: 'border-red-500', needs_review: 'border-amber-500' }

function StepMark({ state, number }) {
  const look = { completed: 'bg-emerald-600 text-white', running: 'bg-blue-600 text-white', failed: 'bg-red-600 text-white', needs_review: 'bg-amber-500 text-ink' }[state] ?? 'bg-surface text-muted ring-1 ring-slate-300'
  return <span className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold transition-colors ${look}`}>{state === 'completed' ? <Check size={16} /> : state === 'running' ? <Loader2 size={16} className="animate-spin" /> : number}</span>
}

function Step({ number, state, title, children, last }) {
  return (
    <li className="relative flex gap-3 pb-7 last:pb-0 sm:gap-4">
      {!last && <span aria-hidden="true" className={`absolute left-[15px] top-8 h-[calc(100%-2rem)] w-0.5 ${state === 'completed' ? 'bg-emerald-500' : 'bg-line'}`} />}
      <StepMark state={state} number={number} />
      <div className="min-w-0 flex-1 pt-1"><h3 className="text-[15px] font-semibold">{title}</h3>{children}</div>
    </li>
  )
}

/** One tool call. Open it to see the inputs and what came back. */
function ToolCheck({ call }) {
  const failed = call.end?.status === 'failed'
  const inputs = Object.entries(call.payload.params).filter(([, v]) => v != null)
  return (
    <details className="group">
      <summary className="flex list-none items-center gap-2 -mx-2 rounded-md px-2 py-1.5 text-[13px] transition-colors hover:bg-slate-100 hover:text-teal-brand">
        {!call.end ? <Loader2 size={14} className="shrink-0 animate-spin text-blue-600" /> : failed ? <X size={14} className="shrink-0 text-red-700" /> : <Check size={14} className="shrink-0 text-emerald-600" />}
        <span className="min-w-0 flex-1">{checkName(call.payload.tool)}</span>
        <ChevronRight size={14} className="shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
      </summary>
      <div className="mb-2 ml-[22px] space-y-1.5 text-xs leading-5 text-muted">
        <p>Tool: {call.payload.tool}{call.end && `, ${call.end.payload.duration_ms} ms`}. {inputs.length ? inputs.map(([k, v]) => `${sentence(k)}: ${Array.isArray(v) ? v.join(', ') : v}`).join('. ') : 'All hospitals and units'}.</p>
        {call.end?.payload.error && <p className="text-red-800">{call.end.payload.error}</p>}
        <ul className="list-disc space-y-1 pl-4 text-slate-700">{call.end?.payload.evidence.map((e) => <li key={e.id}>{e.statement}</li>)}</ul>
      </div>
    </details>
  )
}

function AgentCard({ agent, state, calls, finding }) {
  const Icon = ICONS[agent]
  return (
    <article className={`flex min-w-0 flex-col lift rounded-xl border-[1.5px] bg-surface p-4 ${EDGE[state] ?? 'border-line'}`}>
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-teal-50 text-teal-brand"><Icon size={19} /></span>
        <div className="min-w-0 flex-1"><h4 className="text-sm font-semibold leading-tight">{AGENTS[agent]}</h4><p className="mt-0.5 text-xs leading-4 text-muted">{AGENT_JOBS[agent]}</p></div>
      </div>
      {state && <div className="mt-3"><StatusBadge status={state} label={state === 'running' ? 'Working' : undefined} /></div>}
      {calls?.length > 0 && <div className="mt-2 border-t border-line pt-1.5">{calls.map((c) => <ToolCheck key={c.id} call={c} />)}</div>}
      {finding && <p className="mt-1 border-t border-line pt-3 text-[13px] leading-5"><span className="font-semibold">Found: </span>{finding}</p>}
    </article>
  )
}

/** Pair each tool start with its result. */
function toolCalls(events) {
  const taken = new Set()
  return events.filter((e) => e.event === 'tool_started').map((s) => {
    const end = events.find((e) => e.event === 'tool_finished' && !taken.has(e.id) && e.agent === s.agent && e.payload.tool === s.payload.tool)
    if (end) taken.add(end.id)
    return { ...s, end }
  })
}

/** Shown before the first question. */
export function AgentTeam() {
  return (
    <div>
      <h2 className="mb-3 text-xl font-semibold tracking-tight">Your agent team</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <AgentCard agent="supervisor" />
        {SPECIALISTS.map((a) => <AgentCard key={a} agent={a} />)}
        <AgentCard agent="validation_engine" />
        <article className="lift rounded-xl border-[1.5px] border-dashed border-slate-400 bg-surface/50 p-4"><div className="flex items-start gap-3"><span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface text-slate-600"><UserCheck size={19} /></span><div><h4 className="text-sm font-semibold leading-tight">You</h4><p className="mt-0.5 text-xs leading-4 text-muted">Approve, reject or send back every action. Nothing happens without you.</p></div></div></article>
      </div>
    </div>
  )
}

/** The investigation plan, with each agent's live progress. */
export default function AgentPlan({ events, states, detail }) {
  const intent = events.find((e) => e.event === 'intent')?.payload
  const plan = events.find((e) => e.event === 'plan')?.payload
  const calls = toolCalls(events)
  const chosen = plan?.selected_agents ?? []
  const idle = SPECIALISTS.filter((a) => plan && !chosen.includes(a))
  const checks = events.find((e) => e.event === 'validation')?.payload.checks
  const done = events.some((e) => e.event === 'finished')
  const failed = states.supervisor === 'failed'
  const agentStep = !plan ? 'waiting' : chosen.some((a) => states[a] === 'failed') ? 'failed' : chosen.every((a) => ['completed', 'needs_review'].includes(states[a])) ? 'completed' : 'running'
  const recs = detail?.recommendations ?? []
  const waiting = recs.filter((r) => r.status === 'Pending').length
  if (plan && !chosen.length) return <p className="text-sm text-muted">No agents were needed for this question.</p>
  return (
    <ol>
      <Step number={1} state={plan ? 'completed' : failed ? 'failed' : 'running'} title={plan ? 'Supervisor made the plan' : 'Supervisor is making the plan'}>
        {!plan && !failed && <p className="mt-0.5 text-[13px] text-muted" aria-live="polite">Reading the question and choosing agents. With Gemini this can take up to 30 seconds.</p>}
        {plan && intent && <p className="mt-0.5 text-[13px] text-muted">Topic: {INTENTS[intent.intents[0]]}. Planned by {intent.engine.startsWith('gemini') ? `Gemini (${intent.engine.slice(7)})` : 'built-in rules'}.</p>}
        {plan && <ol className="mt-2.5 list-decimal space-y-1 rounded-lg bg-slate-50 py-3 pl-9 pr-4 text-sm leading-6">{plan.plan.map((s) => <li key={s}>{s}</li>)}</ol>}
      </Step>
      <Step number={2} state={agentStep} title={chosen.length > 1 ? `${chosen.length} agents investigate at the same time` : plan ? 'One agent investigates' : 'Agents investigate'}>
        {plan && <div className={`mt-3 grid items-stretch gap-3 ${['', 'max-w-xl', 'md:grid-cols-2', 'md:grid-cols-2 xl:grid-cols-3'][chosen.length]}`}>{chosen.map((a) => <AgentCard key={a} agent={a} state={states[a]} calls={calls.filter((c) => c.agent === a)} finding={detail?.result.findings?.find((f) => f.agent === a)?.text} />)}</div>}
        {idle.length > 0 && <p className="mt-2 text-xs text-muted">Not needed for this question: {idle.map((a) => AGENTS[a]).join(', ')}</p>}
      </Step>
      <Step number={3} state={states.validation_engine} title="Validation engine checks the evidence">
        {checks && <p className="mt-0.5 text-[13px] text-muted">{checks.filter((c) => c.status === 'pass').length} of {checks.length} checks passed.{checks.filter((c) => c.status !== 'pass').map((c) => ` ${c.check}: ${c.detail}.`).join('')}</p>}
      </Step>
      <Step number={4} last state={!done || !detail || failed ? 'waiting' : waiting ? 'needs_review' : 'completed'} title="You decide">
        <p className="mt-0.5 text-[13px] text-muted">{failed ? 'The investigation stopped, so there is nothing to decide.' : !done || !detail ? 'Suggested actions will wait here for your decision.' : waiting ? `${waiting} suggested action${waiting > 1 ? 's' : ''} waiting for your decision below.` : recs.length ? 'You have decided on every action.' : 'No action is needed.'}</p>
      </Step>
    </ol>
  )
}
