import { AlertTriangle, CheckCircle2, Search, Undo2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import ConfirmVersion from '../components/ConfirmVersion'
import { Button, Card, DataTable, Empty, Loadable, PageHeader, Select, StatusBadge, Tabs } from '../components/ui'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { post, readError } from '../services/api'
import { fmtFull, fmtLongDay } from '../services/format'

function Hit({ h, open }) {
  return (
    <li className="border-l-2 border-line pl-3">
      <p className="flex flex-wrap items-center gap-2 text-sm"><button type="button" className="text-left font-medium hover:underline" onClick={() => open(h.policy_id, h.version)}>{h.policy_name} v{h.version}</button><StatusBadge status={h.effective_status} />{h.in_conflict && <StatusBadge status="Needs Review" label="Version conflict" />}<span className="text-xs text-muted">{h.section}, similarity {h.similarity}</span></p>
      <p className="mt-1 whitespace-pre-line text-[13px] leading-5 text-slate-700">{h.excerpt}</p>
    </li>
  )
}

function PolicySearch({ open }) {
  const [query, setQuery] = useState('')
  const [state, setState] = useState({})
  const search = async (e) => {
    e.preventDefault()
    if (query.trim().length < 3) { setState({ error: 'Type at least 3 characters.' }); return }
    setState({ busy: true })
    try { setState({ data: await post('/api/policies/search', { query: query.trim() }) }) } catch (x) { setState({ error: readError(x) }) }
  }
  const d = state.data
  return (
    <Card title="Search policy text" subtitle="Searches by meaning. Only versions in force are offered as evidence.">
      <form onSubmit={search} className="flex gap-2"><label className="sr-only" htmlFor="policy-search">Search policies</label><input id="policy-search" value={query} onChange={(e) => setQuery(e.target.value)} maxLength={500} placeholder="For example: rest between shifts" className="h-10 min-w-0 flex-1 rounded-full border border-line transition hover:border-[#b3a4f5] px-3 text-sm" /><Button type="submit" variant="dark" icon={Search} busy={state.busy}>Search</Button></form>
      {state.error && <p role="alert" className="mt-2 text-sm text-red-700">{state.error}</p>}
      {d && (
        <div className="mt-4">
          {d.warnings.map((w) => <p key={w} className="mb-3 text-[13px] text-amber-800">{w}</p>)}
          <h3 className="mb-2 text-sm font-semibold">Usable evidence</h3>
          {d.results.length ? <ul className="space-y-3">{d.results.map((h) => <Hit key={h.policy_version_id + h.section + h.similarity} h={h} open={open} />)}</ul> : <Empty>No approved policy matches. Try other words.</Empty>}
          {d.rejected.length > 0 && <details className="mt-4"><summary className="text-sm font-semibold">Similar text that was not used ({d.rejected.length})</summary><ul className="mt-3 space-y-3 opacity-80">{d.rejected.map((h) => <Hit key={h.policy_version_id + h.section + h.similarity} h={h} open={open} />)}</ul></details>}
        </div>
      )}
    </Card>
  )
}

function Compare({ id, versions }) {
  const [older, setOlder] = useState(versions[1].version)
  const [newer, setNewer] = useState(versions[0].version)
  const diff = useApi(`/api/policies/${id}/compare`, { old: older, new: newer })
  const options = versions.map((v) => [v.version, `${v.version} (${v.effective_status})`])
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-3"><Select label="From version" value={older} onChange={(e) => setOlder(e.target.value)} options={options} /><Select label="To version" value={newer} onChange={(e) => setNewer(e.target.value)} options={options} /></div>
      <Loadable query={diff}>{(d) => {
        const changes = d.lines.filter((l) => l.type !== 'same' && !/^\|/.test(l.text))
        if (!changes.length) return <Empty>These versions have the same text.</Empty>
        return <ul className="space-y-1.5 text-[13px] leading-5">{changes.map((l, i) => <li key={i} className={`flex gap-2 rounded-md px-3 py-1.5 ${l.type === 'added' ? 'bg-emerald-50 text-emerald-950' : 'bg-red-50 text-red-950'}`}><b className="w-16 shrink-0 font-medium">{l.type === 'added' ? 'Added' : 'Removed'}</b>{l.text.replace(/^(\d+\.|-|>)\s/, '')}</li>)}</ul>
      }}</Loadable>
    </>
  )
}

/** Shows who settled a version conflict, and lets a manager undo it. */
function Confirmed({ id, record }) {
  const { user, toast, refresh } = useApp()
  const [busy, setBusy] = useState(false)
  const undo = async () => {
    setBusy(true)
    try { await post(`/api/policies/${id}/undo`, { actor: user.name, actor_role: user.role }); toast('Undone. Both versions are approved again.'); refresh() } catch (e) { toast(readError(e), 'error') } finally { setBusy(false) }
  }
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg bg-emerald-50 px-3 py-2.5 text-[13px] text-emerald-950">
      <CheckCircle2 size={15} className="shrink-0" /><span className="flex-1 basis-60">Version {record.version} confirmed by {record.confirmed_by} on {fmtFull(record.confirmed_at)}. It replaces version {record.replaced.join(' and ')}.{record.note && ` “${record.note}”`}</span>
      {user.canDecide && <Button size="sm" icon={Undo2} busy={busy} onClick={undo}>Undo</Button>}
    </div>
  )
}

function Detail({ id, version, setVersion }) {
  const policy = useApi(`/api/policies/${id}`)
  const [tab, setTab] = useState('text')
  return (
    <Loadable query={policy} height="h-96">{(d) => {
      const v = d.versions.find((x) => x.version === version) ?? d.versions.find((x) => x.effective_status === 'Approved') ?? d.versions[0]
      const tabs = [['text', 'Policy text'], ...(d.versions.length > 1 ? [['compare', 'Compare versions']] : []), ['used', 'Used by', d.used_by.length]]
      const shown = tabs.some(([k]) => k === tab) ? tab : 'text'
      return (
        <Card title={v.policy_name} subtitle={v.policy_id} action={<Select label="Version" hideLabel value={v.version} onChange={(e) => setVersion(e.target.value)} options={d.versions.map((x) => [x.version, `Version ${x.version} (${x.effective_status})`])} />}>
          <div className={`mb-4 flex gap-2 rounded-lg px-3 py-2.5 text-[13px] ${d.authority.state === 'clear' ? 'bg-slate-50 text-slate-700' : 'bg-amber-50 text-amber-950'}`}>{d.authority.state !== 'clear' && <AlertTriangle size={15} className="mt-0.5 shrink-0" />}{d.authority.message}{v.effective_status !== 'Approved' && ` You are viewing version ${v.version}, which must not be used as current policy.`}</div>
          {d.confirmation && <Confirmed id={id} record={d.confirmation} />}
          <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-3 text-[13px] sm:grid-cols-3">
            {[['Status', <StatusBadge key="s" status={v.effective_status} />], ['Effective date', fmtLongDay(v.effective_date)], ['Review date', fmtLongDay(v.expiry_date)], ['Department', v.department], ['Owner', v.policy_owner], ['Source file', v.source_file]].map(([k, x]) => <div key={k} className="min-w-0"><dt className="text-muted">{k}</dt><dd className="break-words font-medium">{x}</dd></div>)}
          </dl>
          <Tabs tabs={tabs} value={shown} onChange={setTab} />
          <div className="mt-4">
            {shown === 'text' && <div className="prose-policy max-w-[75ch]"><Markdown remarkPlugins={[remarkGfm]}>{v.content}</Markdown></div>}
            {shown === 'compare' && <Compare key={id} id={id} versions={d.versions} />}
            {shown === 'used' && (d.used_by.length ? <ul className="divide-y divide-line/70">{d.used_by.map((i) => <li key={i.investigation_id}><Link to={`/agents?id=${i.investigation_id}`} className="block py-2 text-sm hover:underline">{i.question}<span className="block text-xs text-muted">{i.investigation_id}, {fmtFull(i.created_at)}</span></Link></li>)}</ul> : <Empty>No investigation has used this policy yet.</Empty>)}
          </div>
        </Card>
      )
    }}</Loadable>
  )
}

export default function Policies() {
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState('')
  const [filter, setFilter] = useState('')
  const [tab, setTab] = useState('list')
  const [settling, setSettling] = useState(null)      // the conflict being settled
  const { user } = useApp()
  const list = useApi('/api/policies')
  const navigate = useNavigate()
  const location = useLocation()
  // "Fix this" on a policy alert opens the choice of version. Clear it so Back does not open it again.
  const settle = location.state?.settle
  useEffect(() => {
    if (!settle || !list.data) return
    const conflict = list.data.conflicts.find((c) => c.policy_id === settle && c.state === 'conflict')
    if (conflict && user.canDecide) setSettling(conflict)
    navigate(location.pathname + location.search, { replace: true, state: null })
  }, [settle, list.data, user.canDecide, navigate, location.pathname, location.search])
  const id = params.get('id') ?? 'POL-SURGE'
  const open = (policy, version) => setParams(version ? { id: policy, v: version } : { id: policy })
  return (
    <>
      <PageHeader title="Policies" description="The agents only use an approved version that is in date." />
      {list.data?.conflicts.map((c) => (
        <div key={c.policy_id} className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-5 py-3.5 text-sm text-amber-950"><AlertTriangle size={17} className="shrink-0" /><span className="flex-1"><b className="font-semibold">{(c.active_versions[0] ?? c.excluded_versions[0]).policy_name}.</b> {c.message}</span><Button size="sm" onClick={() => open(c.policy_id)}>Open policy</Button>{user.canDecide && c.state === 'conflict' && <Button size="sm" variant="primary" onClick={() => { open(c.policy_id); setSettling(c) }}>Confirm which version applies</Button>}</div>
      ))}
      {settling && <ConfirmVersion conflict={settling} onClose={() => setSettling(null)} />}
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <div className="min-w-0 space-y-4">
          <Tabs value={tab} onChange={setTab} tabs={[['list', 'All policies'], ['search', 'Search policy text']]} />
          {tab === 'search' && <PolicySearch open={open} />}
          {tab === 'list' && <Card title="Policies" action={<div className="flex flex-wrap gap-2"><input aria-label="Filter by name" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter by name" className="h-10 w-36 rounded-full border border-line transition hover:border-[#b3a4f5] px-2.5 text-sm" /><Select label="Status" hideLabel value={status} onChange={(e) => setStatus(e.target.value)} options={[['', 'All statuses'], ...['Approved', 'Draft', 'Superseded', 'Expired'].map((s) => [s, s])]} /></div>}>
            <Loadable query={list}>{(d) => <DataTable key={status + filter} rowKey="policy_version_id" pageSize={20} onRowClick={(r) => open(r.policy_id, r.version)} empty="No policies match." rows={d.policies.filter((p) => (!status || p.effective_status === status) && p.policy_name.toLowerCase().includes(filter.trim().toLowerCase()))} columns={[
              { key: 'policy_name', label: 'Policy', render: (r) => <><button type="button" className="text-left font-medium hover:underline">{r.policy_name}</button></> },
              { key: 'version', label: 'Version' }, { key: 'effective_status', label: 'Status', render: (r) => <StatusBadge status={r.effective_status} /> }, { key: 'effective_date', label: 'From', render: (r) => <span className="whitespace-nowrap">{fmtLongDay(r.effective_date)}</span> },
            ]} />}</Loadable>
          </Card>}
        </div>
        <div className="min-w-0 space-y-4"><Detail key={id} id={id} version={params.get('v')} setVersion={(v) => open(id, v)} /></div>
      </div>
    </>
  )
}
