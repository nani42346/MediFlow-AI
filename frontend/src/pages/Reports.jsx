import { Download, Printer } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import RecommendationCard from '../components/RecommendationCard'
import { Button, Card, DataTable, DateInput, Empty, Loadable, PageHeader, Select, StatRow, StatusBadge, Tabs } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { urlWith } from '../services/api'
import { AGENTS, fmtFull, sentence } from '../services/format'

const EMPTY = { date_from: '', date_to: '', intent: '', agent: '', status: '', department: '' }
const DECISIONS = ['Pending', 'Approved', 'Rejected', 'Revision Requested', 'Blocked']

function PrintView({ data, filters, onClose }) {
  useEffect(() => {
    document.body.classList.add('printing')
    const key = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', key)
    return () => { document.body.classList.remove('printing'); window.removeEventListener('keydown', key) }
  }, [onClose])
  const used = Object.entries(filters).filter(([, v]) => v).map(([k, v]) => `${sentence(k)}: ${AGENTS[v] ?? data.filter_options.intents[v] ?? v}`)
  return createPortal(
    <div className="print-root fixed inset-0 z-50 overflow-y-auto bg-[#e9e5f7] p-4 sm:p-8" role="dialog" aria-modal="true" aria-label="Printable report">
      <div className="no-print mx-auto mb-4 flex max-w-4xl justify-end gap-2"><Button onClick={onClose}>Close</Button><Button variant="dark" icon={Printer} onClick={() => window.print()}>Print or save as PDF</Button></div>
      <div className="print-sheet mx-auto max-w-4xl bg-surface p-8 text-[13px] leading-5 shadow-xl">
        <h1 className="text-xl font-semibold">MediFlow AI: investigation report</h1>
        <p className="mt-1 text-muted">Created {fmtFull(new Date())}. {used.length ? used.join(', ') : 'All stored investigations'}. Synthetic data, simulated actions.</p>
        <p className="mt-3">{data.investigations.length} investigations. {DECISIONS.map((s) => `${data.counts[s]} ${s.toLowerCase()}`).join(', ')}.</p>
        {data.investigations.map((i) => (
          <section key={i.investigation_id} className="mt-5 break-inside-avoid border-t border-line pt-3">
            <h2 className="text-sm font-semibold">{i.question}</h2>
            <p className="text-muted">{i.investigation_id}, {i.intent_label}, {fmtFull(i.created_at)}, {i.status}, asked by {i.requested_by}</p>
            <p className="mt-1.5">{i.summary ?? 'No result was stored.'}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5">{data.recommendations.filter((r) => r.investigation_id === i.investigation_id).map((r) => <li key={r.recommendation_id}><b className="font-medium">{r.title}.</b> {r.status}{r.reviewer && ` by ${r.reviewer}, ${fmtFull(r.decided_at)}`}{r.comments && `: “${r.comments}”`}</li>)}</ul>
          </section>
        ))}
      </div>
    </div>,
    document.body,
  )
}

export default function Reports() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const [filters, setFilters] = useState(EMPTY)
  const [decision, setDecision] = useState('')
  const [printing, setPrinting] = useState(false)
  const tab = params.get('tab') ?? 'approvals'
  const report = useApi('/api/reports', filters)
  const approvals = useApi('/api/approvals', { status: 'Pending' })
  const set = (k) => (e) => setFilters({ ...filters, [k]: e.target.value })
  const [options, setOptions] = useState(null)
  useEffect(() => { if (report.data) setOptions(report.data.filter_options) }, [report.data])
  const closePrint = useCallback(() => setPrinting(false), [])
  const c = report.data?.counts
  const kind = { approvals: 'recommendations', recommendations: 'recommendations', investigations: 'investigations', audit: 'audit' }[tab]
  const visible = new Set(report.data?.recommendations.map((r) => r.recommendation_id))
  return (
    <>
      <PageHeader title="Reports" description="What was asked, what the agents suggested and who decided.">
        <a href={urlWith('/api/reports/export', { kind, ...filters })} download className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-300 bg-surface px-3.5 text-sm font-medium transition-colors hover:border-slate-400 hover:bg-slate-50"><Download size={15} />Export {kind} (CSV)</a>
        <Button icon={Printer} disabled={!report.data?.investigations.length} title={report.data?.investigations.length ? undefined : 'There are no investigations to print'} onClick={() => setPrinting(true)}>Printable report</Button>
      </PageHeader>
      <details className="mb-4"><summary className="w-fit text-sm font-medium text-teal-brand hover:underline">Filter{Object.values(filters).some(Boolean) ? ` (${Object.values(filters).filter(Boolean).length} on)` : ''}</summary><div className="mt-3 flex flex-wrap items-end gap-3">
        <DateInput label="From" value={filters.date_from} max={filters.date_to || undefined} onChange={set('date_from')} /><DateInput label="To" value={filters.date_to} min={filters.date_from || undefined} onChange={set('date_to')} />
        <Select label="Investigation type" value={filters.intent} onChange={set('intent')} options={[['', 'All types'], ...Object.entries(options?.intents ?? {})]} />
        <Select label="Agent" value={filters.agent} onChange={set('agent')} options={[['', 'All agents'], ...Object.entries(options?.agents ?? {})]} />
        <Select label="Status" value={filters.status} onChange={set('status')} options={[['', 'All statuses'], ...(options?.statuses ?? []).map((s) => [s, s])]} />
        <Select label="Department" value={filters.department} onChange={set('department')} options={[['', 'All departments'], ...(options?.departments ?? []).map((s) => [s, s])]} />
        {Object.values(filters).some(Boolean) && <Button variant="ghost" onClick={() => setFilters(EMPTY)}>Clear filters</Button>}
      </div></details>
      <StatRow items={[{ label: 'Questions asked', value: report.data?.investigations.length }, { label: 'Waiting for a decision', value: c?.Pending }, { label: 'Approved', value: c?.Approved }, { label: 'Rejected', value: c?.Rejected }]} />
      <Card className="mt-4" bodyClass="p-5 pt-3">
        <Tabs value={tab} onChange={(t) => setParams({ tab: t })} tabs={[['approvals', 'Pending approvals', c?.Pending], ['recommendations', 'Recommendations'], ['investigations', 'Investigations'], ['audit', 'Audit log']]} />
        <div className="mt-4">
          {tab === 'approvals' && <Loadable query={approvals}>{(list) => {
            const rows = list.filter((r) => visible.has(r.recommendation_id))
            return rows.length ? <div className="divide-y divide-line">{rows.map((r) => <div key={r.recommendation_id} className="py-4 first:pt-0"><RecommendationCard rec={r} onDecided={() => { approvals.reload(); report.reload() }} onFollowUp={(x) => navigate(`/agents?id=${x}`)} /><Link to={`/agents?id=${r.investigation_id}`} className="mt-1 inline-block text-[13px] font-medium text-teal-brand hover:underline">Open the investigation</Link></div>)}</div> : <Empty>Nothing is waiting for a decision{Object.values(filters).some(Boolean) ? ' with these filters' : ''}.</Empty>
          }}</Loadable>}
          {tab === 'recommendations' && <Loadable query={report}>{(d) => <>
            <div className="mb-3 flex"><Select label="Decision" value={decision} onChange={(e) => setDecision(e.target.value)} options={[['', 'All decisions'], ...DECISIONS.map((s) => [s, s])]} /></div>
            <DataTable key={decision} rowKey="recommendation_id" rows={d.recommendations.filter((r) => !decision || r.status === decision)} onRowClick={(r) => navigate(`/agents?id=${r.investigation_id}`)} empty="No recommendations match." columns={[
              { key: 'title', label: 'Recommendation', render: (r) => <><span className="font-medium">{r.title}</span><span className="block text-xs text-muted">{r.recommendation_id}</span></> }, { key: 'department', label: 'Department' }, { key: 'status', label: 'Decision', render: (r) => <StatusBadge status={r.status} /> },
              { key: 'reviewer', label: 'Reviewer', render: (r) => r.reviewer ?? 'Not decided' }, { key: 'comments', label: 'Comment', render: (r) => <span className="block max-w-xs">{r.comments || 'None'}</span> }, { key: 'decided_at', label: 'Decided', render: (r) => <span className="whitespace-nowrap">{r.decided_at ? fmtFull(r.decided_at) : 'Not decided'}</span> },
            ]} /></>}</Loadable>}
          {tab === 'investigations' && <Loadable query={report}>{(d) => <DataTable rowKey="investigation_id" rows={d.investigations} onRowClick={(r) => navigate(`/agents?id=${r.investigation_id}`)} empty="No investigations match." columns={[
            { key: 'question', label: 'Question', render: (r) => <><span className="font-medium">{r.question}</span><span className="block text-xs text-muted">{r.investigation_id}</span></> }, { key: 'intent_label', label: 'Type' }, { key: 'agents', label: 'Agents', render: (r) => r.agents.map((a) => AGENTS[a].replace(' Agent', '')).join(', ') || 'None' },
            { key: 'recommendation_count', label: 'Actions', align: 'right' }, { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> }, { key: 'created_at', label: 'Asked', render: (r) => <span className="whitespace-nowrap">{fmtFull(r.created_at)}</span> },
          ]} />}</Loadable>}
          {tab === 'audit' && <Loadable query={report}>{(d) => <DataTable rowKey="id" rows={d.audit} pageSize={15} empty="No audit entries in this period." columns={[
            { key: 'created_at', label: 'Time', render: (r) => <span className="whitespace-nowrap">{fmtFull(r.created_at)}</span> }, { key: 'actor', label: 'Who' }, { key: 'action', label: 'Action', render: (r) => sentence(r.action) }, { key: 'entity_id', label: 'Record', render: (r) => <span className="whitespace-nowrap">{r.entity_id}</span> }, { key: 'detail', label: 'Detail' },
          ]} />}</Loadable>}
        </div>
      </Card>
      {printing && <PrintView data={report.data} filters={filters} onClose={closePrint} />}
    </>
  )
}
