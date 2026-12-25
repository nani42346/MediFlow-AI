import { Check } from 'lucide-react'
import { useState } from 'react'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { post, readError } from '../services/api'
import { fmtLongDay } from '../services/format'
import { Button, Loadable, Modal } from './ui'

/** A manager chooses which of the approved versions applies. `conflict` comes from /api/policies. */
export default function ConfirmVersion({ conflict, onClose }) {
  const { user, toast, refresh } = useApp()
  const [newest, older] = conflict.active_versions
  const diff = useApi(`/api/policies/${conflict.policy_id}/compare`, { old: older.version, new: newest.version })
  const [version, setVersion] = useState(null)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const others = conflict.active_versions.filter((v) => v.version !== version).map((v) => v.version).join(' and ')

  const confirm = async () => {
    setBusy(true); setError(null)
    try {
      await post(`/api/policies/${conflict.policy_id}/confirm`, { version, actor: user.name, actor_role: user.role, note })
      toast(`${newest.policy_name}: version ${version} now applies.`)
      refresh(); onClose()
    } catch (e) { setError(readError(e)); setBusy(false) }
  }
  return (
    <Modal title={`${newest.policy_name}: which version applies?`} onClose={onClose} wide>
      <Loadable query={diff}>{(d) => {
        const only = (type) => d.lines.filter((l) => l.type === type && /^(\d+\.|-)\s/.test(l.text)).map((l) => l.text.replace(/^(\d+\.|-)\s/, ''))
        const rules = { [newest.version]: only('added'), [older.version]: only('removed') }
        return (
          <fieldset>
            <legend className="mb-3 text-sm text-muted">Read what is different, then choose one.</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {conflict.active_versions.map((v) => (
                <label key={v.version} className={`cursor-pointer rounded-xl border-[1.5px] p-4 transition-colors ${version === v.version ? 'border-teal-brand bg-teal-50' : 'border-line hover:border-[#b3a4f5]'}`}>
                  <span className="flex items-center gap-2 font-semibold"><input type="radio" name="version" value={v.version} checked={version === v.version} onChange={() => { setVersion(v.version); setError(null) }} className="h-4 w-4 accent-[var(--color-teal-brand)]" />Version {v.version}</span>
                  <span className="mt-1 block text-xs text-muted">{fmtLongDay(v.effective_date)} to {fmtLongDay(v.expiry_date)}</span>
                  {rules[v.version]?.length > 0 && <><span className="mt-3 block text-xs font-medium text-muted">Only in this version</span><ul className="mt-1 list-disc space-y-1 pl-4 text-[13px] leading-5 text-slate-700">{rules[v.version].map((r) => <li key={r}>{r}</li>)}</ul></>}
                </label>
              ))}
            </div>
          </fieldset>
        )
      }}</Loadable>
      <label className="mt-4 block text-[13px] font-medium">Reason (optional)
        <textarea value={note} maxLength={1000} rows={2} onChange={(e) => setNote(e.target.value)} className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-surface px-3 py-2 text-sm font-normal" />
      </label>
      {error && <p role="alert" className="mt-2 text-[13px] text-red-700">{error}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button variant="primary" icon={Check} busy={busy} disabled={!version} onClick={confirm}>{version ? `Confirm version ${version}` : 'Choose a version'}</Button>
        {version && <p className="text-[13px] text-muted">Version {others} will be marked as superseded. You can undo this.</p>}
      </div>
    </Modal>
  )
}
