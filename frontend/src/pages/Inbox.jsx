import { Check, CheckCheck, FlaskConical, Inbox as InboxIcon, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, Empty, Loadable, StatusBadge, Tabs } from '../components/ui'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { post, readError } from '../services/api'
import { fmtFull } from '../services/format'

const EMPTY = { New: 'No new tasks. Actions appear here when a manager approves them.', Accepted: 'No tasks are being worked on.', Done: 'No finished tasks yet.' }

/** One approved action. The department accepts it, then marks it as done. */
function Task({ task, onMoved }) {
  const { user, toast, refresh } = useApp()
  const [finishing, setFinishing] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const move = async (step) => {
    setBusy(true); setError(null)
    try {
      const t = await post(`/api/inbox/${task.recommendation_id}/${step}`, { actor: user.name, actor_role: user.role, note })
      toast(t.result ?? (step === 'accept' ? `${task.department} accepted the task.` : `${task.department} finished the task.`))
      refresh(); onMoved()
    } catch (e) { setError(readError(e)) } finally { setBusy(false) }
  }
  return (
    <article className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-72">
          <p className="mb-1 flex flex-wrap items-center gap-2 text-xs text-muted"><StatusBadge status={task.priority} label={`${task.priority} priority`} />{task.department}</p>
          <h3 className="text-[15px] font-semibold">{task.title}</h3>
          <p className="mt-0.5 max-w-[70ch] text-sm leading-6 text-slate-700">{task.detail}</p>
        </div>
        {user.canDecide && !finishing && task.status === 'New' && <Button size="sm" variant="primary" icon={Check} busy={busy} onClick={() => move('accept')}>Accept</Button>}
        {user.canDecide && !finishing && task.status === 'Accepted' && <Button size="sm" variant="primary" icon={CheckCheck} onClick={() => setFinishing(true)}>Mark as done</Button>}
      </div>
      {finishing && task.status === 'Accepted' && (
        <div className="mt-3 max-w-2xl rounded-lg bg-slate-100 p-3">
          <label className="text-[13px] font-medium">What was done? (optional)
            <textarea autoFocus value={note} maxLength={1000} rows={2} onChange={(e) => setNote(e.target.value)} className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-surface px-3 py-2 text-sm font-normal" />
          </label>
          <div className="mt-2 flex gap-2"><Button size="sm" variant="primary" icon={CheckCheck} busy={busy} onClick={() => move('done')}>Mark as done</Button><Button size="sm" variant="ghost" icon={Undo2} onClick={() => setFinishing(false)}>Cancel</Button></div>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-[13px] text-red-700">{error}</p>}
      <ul className="mt-2 space-y-0.5 text-[13px] text-muted">
        <li>Approved by {task.approved_by ?? 'a manager'} on {fmtFull(task.approved_at)}. <Link to={`/agents?id=${task.investigation_id}`} className="font-medium text-teal-brand hover:underline">See the investigation</Link></li>
        {task.accepted_at && <li>Accepted by {task.accepted_by} on {fmtFull(task.accepted_at)}</li>}
        {task.done_at && <li>Done by {task.done_by} on {fmtFull(task.done_at)}{task.note && `: “${task.note}”`}</li>}
      </ul>
      {(task.result ?? task.simulated_result) && <p className="mt-2 flex gap-2 text-[13px] text-blue-900"><FlaskConical size={15} className="mt-0.5 shrink-0" />{task.result ?? task.simulated_result}</p>}
    </article>
  )
}

export default function Inbox() {
  const { user } = useApp()
  const [params, setParams] = useSearchParams()
  const query = useApi('/api/inbox')
  const [status, setStatus] = useState('New')
  const picked = params.get('department') ?? ''
  const pick = (d) => setParams(d ? { department: d } : {})
  return (
    <div className="space-y-5">
      <div><h1 className="text-[28px] font-semibold tracking-tight">Department inbox</h1><p className="mt-1 text-sm text-muted">Approved actions arrive here. The department accepts each one, then marks it as done. No real department is contacted.</p></div>
      <Loadable query={query}>{(data) => {
        const mine = data.tasks.filter((t) => !picked || t.department === picked)
        const count = (s) => mine.filter((t) => t.status === s).length
        const rows = mine.filter((t) => t.status === status)
        const waiting = data.tasks.filter((t) => t.status === 'New').length
        const box = (name, label, fresh) => (
          <button key={label} type="button" aria-pressed={picked === name} onClick={() => pick(name)} className={`flex shrink-0 items-center justify-between gap-3 rounded-full px-4 py-2.5 text-left text-sm transition-colors ${picked === name ? 'bg-solid font-semibold text-on-solid' : 'hover:bg-slate-100'}`}>
            <span>{label}</span>{fresh > 0 && <span aria-label={`${fresh} new`} className="flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1.5 text-[11px] font-semibold text-white">{fresh}</span>}
          </button>
        )
        return (
          <div className="grid items-start gap-5 lg:grid-cols-[270px_minmax(0,1fr)]">
            <Card title="Departments" bodyClass="p-3">
              <div role="group" aria-label="Department" className="no-bar flex gap-1 overflow-x-auto lg:flex-col">{box('', 'All departments', waiting)}{data.departments.map((d) => box(d.department, d.department, d.new))}</div>
            </Card>
            <Card title={picked || 'All departments'} subtitle={user.canDecide ? undefined : 'Your role can view tasks but not update them.'}>
              <Tabs value={status} onChange={setStatus} tabs={[['New', 'New', count('New')], ['Accepted', 'In progress', count('Accepted')], ['Done', 'Done', count('Done')]]} />
              <div className="mt-5">{rows.length ? <div className="divide-y divide-line">{rows.map((t) => <Task key={t.recommendation_id} task={t} onMoved={query.reload} />)}</div> : <Empty icon={InboxIcon}>{EMPTY[status]}</Empty>}</div>
            </Card>
          </div>
        )
      }}</Loadable>
    </div>
  )
}
