import { AlertTriangle, ChevronRight, History, Plus, Send } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import AgentPlan, { AgentTeam } from '../components/AgentPlan'
import RecommendationCard from '../components/RecommendationCard'
import { Button, Card, DataTable, Empty, ErrorState, Loadable, Modal, StatusBadge, Tabs } from '../components/ui'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { agentScript, agentStates, useInvestigation } from '../hooks/useInvestigation'
import { followInvestigation, restAgent, startThinking } from '../services/agentMood'
import { readError } from '../services/api'
import { fmtFull } from '../services/format'

const EXAMPLES = ['Will beds be available tomorrow?', 'Why are emergency patients waiting when some beds are vacant?', 'Do we have enough ICU nurses for the next shift?', 'What is causing discharge delays?', 'Which surge policy is approved?', 'What happens if emergency admissions rise by 30%?']

/** Beds needed against beds available, unit by unit. */
function Forecast({ data }) {
  const rows = [...data.units].sort((a, b) => b.shortfall - a.shortfall)
  return (
    <div className="mt-5">
      <h3 className="mb-2 text-sm font-semibold">Beds by unit, until {fmtFull(data.until)}</h3>
      <DataTable rows={rows} rowKey="unit_id" columns={[
        { key: 'unit', label: 'Unit' },
        { key: 'shortfall', label: 'Result', render: (r) => <StatusBadge status={r.shortfall ? 'fail' : 'pass'} label={r.shortfall ? `${r.shortfall} short` : 'Enough'} /> },
        { key: 'demand', label: 'Patients needing a bed', align: 'right' }, { key: 'supply', label: 'Beds available', align: 'right' },
      ]} />
    </div>
  )
}

function Answer({ detail, reload, open }) {
  const [all, setAll] = useState(false)
  const r = detail.result
  if (r.error) return <Card title="Answer"><ErrorState message={r.error} /></Card>
  if (detail.intent === 'out_of_scope') return <Card title="Answer"><p className="max-w-[75ch] text-[15px] leading-7">{r.summary}</p></Card>
  const notes = [...(r.validation.escalations ?? []), ...r.warnings]
  return (
    <>
      <Card title="Answer">
        <p className="max-w-[75ch] text-[15px] leading-7">{r.summary}</p>
        {r.impact && <p className="mt-2 max-w-[75ch] text-sm leading-6"><span className="font-semibold">Impact:</span> {r.impact}</p>}
        {r.forecast && <Forecast data={r.forecast} />}
        {notes.length > 0 && (
          <details className="mt-3 text-sm" open={detail.status === 'Needs Review'}>
            <summary className="flex w-fit list-none items-center gap-1.5 font-medium text-amber-800 hover:underline"><AlertTriangle size={15} />{notes.length} thing{notes.length > 1 ? 's' : ''} to check</summary>
            <ul className="mt-2 max-w-[75ch] list-disc space-y-1 pl-6 text-[13px] leading-5 text-slate-700">{notes.map((w) => <li key={w}>{w}</li>)}</ul>
          </details>
        )}
        <p className="mt-3 text-xs text-muted">Written by {r.written_by === 'rules' ? 'built-in rules' : `Gemini (${r.written_by})`}. Data from {fmtFull(detail.data_as_of)}.</p>
      </Card>
      {detail.recommendations.length > 0 && (
        <Card title="Suggested actions" subtitle="Most urgent first. Approved actions are simulated; nothing real is changed.">
          <div className="divide-y divide-line">{(all ? detail.recommendations : detail.recommendations.slice(0, 3)).map((x) => <RecommendationCard key={x.recommendation_id} rec={x} onDecided={reload} onFollowUp={open} evidence={r.evidence} />)}</div>
          {detail.recommendations.length > 3 && <Button className="mt-4" size="sm" onClick={() => setAll(!all)}>{all ? 'Show the first 3 only' : `Show all ${detail.recommendations.length} actions`}</Button>}
        </Card>
      )}
      <Proof result={r} />
    </>
  )
}

function Proof({ result: r }) {
  const [tab, setTab] = useState('evidence')
  return (
    <details className="panel group rounded-xl bg-surface">
      <summary className="flex list-none items-center gap-2 px-5 py-4 text-sm font-semibold"><ChevronRight size={16} className="text-slate-400 transition-transform group-open:rotate-90" />All evidence, policies and safety checks<span className="ml-auto text-xs font-normal text-muted">Evidence {r.evidence_completeness}% complete</span></summary>
      <div className="px-5 pb-5">
        <Tabs value={tab} onChange={setTab} tabs={[['evidence', 'Evidence', r.evidence.length], ['policies', 'Policies', r.policy_references.length], ['checks', 'Safety checks', r.validation.checks.length], ['why', 'Reasoning']]} />
        <div className="mt-4 text-sm">
          {tab === 'evidence' && <><p className="mb-3 text-[13px] text-muted">{r.evidence_completeness}% complete: {r.validation.completeness_method}.</p><ul className="space-y-2.5">{r.evidence.map((e) => <li key={e.id}>{e.statement}<span className="block text-xs text-muted">{e.id}, from {e.source}</span></li>)}</ul></>}
          {tab === 'policies' && (r.policy_references.length ? <ul className="space-y-2">{r.policy_references.map((p) => <li key={p.policy_version_id} className="flex flex-wrap items-center gap-2"><Link to={`/policies?id=${p.policy_id}`} className="font-medium hover:underline">{p.policy_name}</Link><span className="text-muted">version {p.version}</span>{p.conflict ? <StatusBadge status="Needs Review" label="Version conflict" /> : <StatusBadge status="Approved" />}</li>)}</ul> : <Empty>No policy was used.</Empty>)}
          {tab === 'policies' && r.policy_passages?.length > 0 && <ul className="mt-4 space-y-3">{r.policy_passages.map((p) => <li key={p.policy_version_id + p.section + p.similarity} className="border-l-2 border-line pl-3 text-[13px]"><p className="font-medium">{p.policy_name} v{p.version}, {p.section}</p><p className="mt-0.5 whitespace-pre-line leading-5 text-slate-700">{p.excerpt}</p></li>)}</ul>}
          {tab === 'checks' && <ul className="space-y-2.5">{r.validation.checks.map((c) => <li key={c.check} className="flex items-start gap-3"><span className="w-20 shrink-0"><StatusBadge status={c.status} /></span><span><span className="font-medium">{c.check}</span><span className="block text-[13px] text-muted">{c.detail}</span></span></li>)}</ul>}
          {tab === 'why' && (r.reasoning?.length ? <ul className="max-w-[75ch] list-disc space-y-1.5 pl-5 leading-6">{r.reasoning.map((x) => <li key={x}>{x}</li>)}</ul> : <Empty>No extra reasoning was recorded.</Empty>)}
        </div>
      </div>
    </details>
  )
}

function Past({ onClose, open, current }) {
  const history = useApi('/api/investigations', { limit: 30 })
  return (
    <Modal title="Past investigations" onClose={onClose}>
      <Loadable query={history}>{(list) => list.length ? <ul className="-mx-2">{list.map((i) => (
        <li key={i.investigation_id}><button type="button" onClick={() => { open(i.investigation_id); onClose() }} className={`flex w-full items-start justify-between gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-slate-50 ${i.investigation_id === current ? 'bg-slate-100' : ''}`}><span className="text-sm"><span className="font-medium">{i.question}</span><span className="block text-xs text-muted">{fmtFull(i.created_at)}</span></span><StatusBadge status={i.status} /></button></li>
      ))}</ul> : <Empty icon={History}>Your questions will be listed here.</Empty>}</Loadable>
    </Modal>
  )
}

export default function Investigation() {
  const { toast } = useApp()
  const [params, setParams] = useSearchParams()
  const { state: navState } = useLocation()
  const navigate = useNavigate()
  const id = params.get('id')
  const [question, setQuestion] = useState('')
  const [formError, setFormError] = useState(null)
  const [starting, setStarting] = useState(false)
  const [past, setPast] = useState(false)
  const inv = useInvestigation(id)
  const states = useMemo(() => agentStates(inv.events, inv.detail), [inv.events, inv.detail])
  // Let the moving agent act out the investigation, but only one that ran while this page was open.
  const watched = useRef(null)
  useEffect(() => {
    if (!id) { if (watched.current !== 'new') restAgent(); return }
    if (!inv.detail) return
    if (watched.current === 'new' || inv.detail.status === 'Running') watched.current = id
    if (watched.current === id) followInvestigation(id, agentScript(inv.events, inv.detail, states))
    else restAgent()
  }, [id, inv.events, inv.detail, states])
  useEffect(() => restAgent, [])
  const open = (x) => { setParams({ id: x }); window.scrollTo({ top: 0 }) }

  const ask = async (text, hospital) => {
    const q = text.trim()
    if (q.length < 3) { setFormError('Type a question first.'); return }
    setStarting(true); setFormError(null)
    watched.current = 'new'; startThinking()
    try { open(await inv.start(q, hospital)); setQuestion('') } catch (e) { watched.current = null; restAgent(); setFormError(readError(e)); toast(readError(e), 'error') } finally { setStarting(false) }
  }
  // Another page can hand over a question. Run it once, then clear it so Back does not run it again.
  const handled = useRef(null)
  useEffect(() => {
    if (navState?.question && handled.current !== navState) { handled.current = navState; navigate('.', { replace: true, state: null }); ask(navState.question, navState.hospital_id) }
  })
  const d = inv.detail
  return (
    <div className="mx-auto max-w-5xl">
      <div className={`flex flex-wrap items-center justify-between gap-3 ${id ? 'mb-4' : 'indigo-wide rounded-t-2xl px-6 pb-6 pt-8 text-white sm:px-8'}`}>
        <div><h1 className={`font-semibold tracking-tight ${id ? 'text-[28px]' : 'text-[34px] leading-tight sm:text-[40px]'}`}>Ask the <em className={`font-accent font-normal ${id ? 'text-teal-brand' : 'text-lime-brand'}`}>agents</em></h1>{!id && <p className="mt-1 text-sm text-[#cfc6f5]">Ask one question. The agents plan it, check the hospital data and suggest what to do.</p>}</div>
        <div className="flex gap-2">{id && <Button icon={Plus} onClick={() => { setParams({}); setFormError(null) }}>New question</Button>}<Button variant={id ? 'ghost' : 'outline'} icon={History} onClick={() => setPast(true)}>Past investigations</Button></div>
      </div>
      {!id && (
        <>
          <form onSubmit={(e) => { e.preventDefault(); ask(question) }} className="indigo-wide rounded-b-2xl px-6 pb-8 shadow-[0_26px_46px_-26px_rgba(31,22,89,0.9)] sm:px-8">
            <div className="flex flex-col gap-2 rounded-[1.9rem] bg-surface p-2 transition-shadow focus-within:shadow-[0_0_0_4px_rgba(213,243,91,0.4)] hover:shadow-[0_0_0_4px_rgba(179,164,245,0.4)] sm:flex-row">
            <label className="sr-only" htmlFor="question">Your question</label>
            <input id="question" value={question} maxLength={500} onChange={(e) => { setQuestion(e.target.value); setFormError(null) }} placeholder="Ask about beds, waiting patients, staff or policies" className="h-12 min-w-0 flex-1 rounded-full px-5 text-base text-ink outline-none" />
            <Button type="submit" variant="lime" icon={Send} busy={starting} className="h-12 px-7">Ask</Button>
            </div>
          </form>
          {formError && <p role="alert" className="mt-2 text-sm text-red-700">{formError}</p>}
          <div className="mb-10 mt-5 grid gap-3 sm:grid-cols-2">{EXAMPLES.map((q) => <button key={q} type="button" disabled={starting} onClick={() => ask(q)} className="flex items-center lift justify-between gap-3 rounded-full bg-surface px-5 py-3 text-left text-sm text-slate-700 hover:text-teal-brand">{q}<ChevronRight size={15} className="shrink-0 text-slate-400" /></button>)}</div>
          <AgentTeam />
        </>
      )}
      {id && (
        <div className="space-y-4">
          {inv.error && <Card><ErrorState message={inv.error} onRetry={inv.reload} /></Card>}
          <Card bodyClass="p-5 sm:p-6">
            <div className="mb-6 flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
              <div className="min-w-0"><p className="text-xs text-muted">Investigation plan for{d?.parent_investigation_id ? ' (second look)' : ''}</p><h2 className="mt-0.5 text-xl tracking-tight font-semibold">{d?.question ?? 'Loading'}</h2>{d?.result.reviewer_note && <p className="mt-1 text-[13px] text-muted">Your comment: “{d.result.reviewer_note}”</p>}</div>
              {d && <StatusBadge status={d.status} />}
            </div>
            <AgentPlan events={inv.events} states={states} detail={d} />
          </Card>
          {d && d.status !== 'Running' && <Answer key={id} detail={d} reload={inv.reload} open={open} />}
        </div>
      )}
      {past && <Past onClose={() => setPast(false)} open={open} current={id} />}
    </div>
  )
}
