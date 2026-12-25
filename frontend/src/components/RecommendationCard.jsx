import { Check, FlaskConical, PencilLine, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useApp } from '../hooks/AppContext'
import { post, readError } from '../services/api'
import { AGENTS, fmtFull } from '../services/format'
import { Button, StatusBadge } from './ui'

const DONE = { approve: 'approved', reject: 'rejected', revise: 'sent back for revision' }

/** One suggested action. A comment box opens only when it is needed. */
export default function RecommendationCard({ rec, onDecided, onFollowUp, evidence = [] }) {
  const { user, toast, refresh } = useApp()
  const [mode, setMode] = useState(null)      // 'reject' or 'revise' while a comment is being written
  const [comments, setComments] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  const decide = async (action) => {
    if (action !== 'approve' && !comments.trim()) { setError('Please write a short comment first.'); return }
    setBusy(action); setError(null)
    try {
      const r = await post(`/api/approvals/${rec.recommendation_id}/${action}`, { reviewer: user.name, reviewer_role: user.role, comments: action === 'approve' ? '' : comments })
      toast(r.simulated_result ?? `Recommendation ${DONE[action]}.`)
      refresh(); onDecided?.()
      if (r.follow_up_investigation_id) onFollowUp?.(r.follow_up_investigation_id)
    } catch (e) { setError(readError(e)) } finally { setBusy(null) }
  }
  const open = (m) => { setMode(m); setError(null) }
  const proof = evidence.filter((e) => rec.evidence_ids.includes(e.id))
  return (
    <article className="-mx-3 rounded-lg px-3 py-4 transition-colors hover:bg-slate-50">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 max-w-2xl flex-1 basis-72">
          <h3 className="text-[15px] font-semibold">{rec.title}</h3>
          {rec.impact && <p className="mt-0.5 text-sm text-muted">{rec.impact}</p>}
        </div>
        {rec.status === 'Pending' && user.canDecide && !mode ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="primary" icon={Check} busy={busy === 'approve'} onClick={() => decide('approve')}>Approve</Button>
            <Button size="sm" icon={PencilLine} disabled={!!busy} onClick={() => open('revise')}>Revise</Button>
            <Button size="sm" variant="danger" icon={X} disabled={!!busy} onClick={() => open('reject')}>Reject</Button>
          </div>
        ) : <StatusBadge status={rec.status} />}
      </div>
      {mode && rec.status === 'Pending' && (
        <div className="mt-3 max-w-2xl rounded-lg bg-slate-100 p-3">
          <label className="text-[13px] font-medium">{mode === 'reject' ? 'Why are you rejecting this?' : 'What should the agents look at again?'}
            <textarea autoFocus value={comments} maxLength={1000} rows={2} onChange={(e) => { setComments(e.target.value); setError(null) }} className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-surface px-3 py-2 text-sm font-normal" />
          </label>
          <div className="mt-2 flex gap-2"><Button size="sm" variant={mode === 'reject' ? 'danger' : 'primary'} busy={!!busy} onClick={() => decide(mode)}>{mode === 'reject' ? 'Reject action' : 'Investigate again'}</Button><Button size="sm" variant="ghost" onClick={() => setMode(null)}>Cancel</Button></div>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-[13px] text-red-700">{error}</p>}
      {rec.status === 'Pending' && !user.canDecide && <p className="mt-2 text-[13px] text-muted">Your role can view this but not decide. Sign in as a manager to decide.</p>}
      {rec.validation.reasons?.length > 0 && <ul className={`mt-2 text-[13px] ${rec.status === 'Blocked' ? 'text-red-800' : 'text-amber-900'}`}>{rec.validation.reasons.map((r) => <li key={r}>{r}.</li>)}</ul>}
      {rec.approvals.map((a) => <p key={a.created_at} className="mt-2 text-[13px] text-slate-700">{a.decision} by {a.reviewer} on {fmtFull(a.created_at)}{a.comments && `: “${a.comments}”`}</p>)}
      {rec.simulated_result && <p className="mt-2 flex gap-2 text-[13px] text-blue-900"><FlaskConical size={15} className="mt-0.5 shrink-0" />{rec.simulated_result}</p>}
      {rec.status === 'Approved' && <Link to={`/inbox?department=${encodeURIComponent(rec.department || 'Unassigned')}`} className="mt-2 inline-block text-[13px] font-medium text-teal-brand hover:underline">Sent to the {rec.department || 'Unassigned'} inbox</Link>}
      <details className="mt-2 text-[13px]">
        <summary className="w-fit font-medium text-teal-brand hover:underline">Details and evidence</summary>
        <div className="mt-2 max-w-3xl space-y-2 leading-5 text-slate-700">
          <p>{rec.detail}</p>
          {proof.length > 0 && <ul className="list-disc space-y-1 pl-5">{proof.map((e) => <li key={e.id}>{e.statement}</li>)}</ul>}
          <p className="text-xs text-muted">{rec.priority} priority. {rec.department}. Suggested by the {AGENTS[rec.agent]}. Policies: {rec.policy_refs.join(', ') || 'none'}. Evidence: {rec.evidence_ids.join(', ')}</p>
        </div>
      </details>
    </article>
  )
}
