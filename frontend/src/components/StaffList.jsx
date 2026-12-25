import { Clock } from 'lucide-react'
import { useState } from 'react'
import { fmtDay, fmtTime } from '../services/format'
import { Card, DataTable, Select, StatusBadge } from './ui'

const TONE = { 'On duty': 'On Duty', 'Off duty': 'waiting', Absent: 'Sick Leave', 'Not active': 'skipped' }
const hours = (s) => `${fmtTime(s.start)} to ${fmtTime(s.end)}`

/** How many people work each shift, and every staff member with their duty time. */
export default function StaffList({ data }) {
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [status, setStatus] = useState('')
  const q = search.trim().toLowerCase()
  const rows = data.staff.filter((s) => (!q || s.staff_name.toLowerCase().includes(q)) && (!role || s.designation === role) && (!status || s.status === status))
  return (
    <div className="space-y-4">
      {data.hospitals.length > 1 && (
        <Card title="Staff in each hospital">
          <DataTable rowKey="hospital_id" rows={data.hospitals} columns={[
            { key: 'hospital_name', label: 'Hospital', render: (r) => <span className="font-medium">{r.hospital_name}</span> }, { key: 'total', label: 'Total staff', align: 'right' }, { key: 'on_duty', label: 'On duty now', align: 'right' }, { key: 'off_duty', label: 'Off duty', align: 'right' }, { key: 'absent', label: 'Absent', align: 'right' },
          ]} />
        </Card>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        {data.shifts.map((s) => (
          <div key={s.start} className={`panel lift rounded-xl bg-surface p-5 ${s.now ? 'ring-2 ring-emerald-500' : ''}`}>
            <p className="flex items-center justify-between gap-2 text-sm font-semibold">{s.shift} shift{s.now ? <StatusBadge status="On Duty" label="Working now" /> : <span className="text-xs font-normal text-muted">{fmtDay(s.start)}</span>}</p>
            <p className="mt-1.5 flex items-center gap-1.5 text-[13px] text-muted"><Clock size={14} />{hours(s)}</p>
            <p className="mt-2 text-[28px] font-semibold leading-tight">{s.working}<span className="ml-1 text-[13px] font-normal text-muted">staff{s.absent > 0 && `, ${s.absent} absent`}</span></p>
          </div>
        ))}
      </div>
      <Card title="Staff and duty timings" subtitle={`${rows.length} of ${data.staff.length} people. Names are fictional.`}>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs font-medium text-muted">Find a person<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name" className="h-10 w-44 rounded-full border border-line px-3.5 transition hover:border-[#b3a4f5] text-sm text-ink" /></label>
          <Select label="Role" value={role} onChange={(e) => setRole(e.target.value)} options={[['', 'All roles'], ...data.roles.map((r) => [r.designation, `${r.designation} (${r.count})`])]} />
          <Select label="Duty" value={status} onChange={(e) => setStatus(e.target.value)} options={[['', 'Everyone'], ['On duty', 'On duty now'], ['Off duty', 'Off duty'], ['Absent', 'Absent']]} />
        </div>
        <DataTable key={`${q}${role}${status}${data.staff[0]?.staff_id}${data.staff.length}`} rowKey="staff_id" rows={rows} pageSize={12} empty="No staff match these filters." columns={[
          { key: 'staff_name', label: 'Name', render: (r) => <span className="font-medium">{r.staff_name}</span> },
          { key: 'status', label: 'Now', render: (r) => <StatusBadge status={TONE[r.status]} label={r.status} /> },
          { key: 'duty', label: 'Duty timing', render: (r) => (r.duty ? <span className="whitespace-nowrap">{r.duty.shift}, {hours(r.duty)}<span className="block text-xs text-muted">{r.status === 'On duty' ? 'Working now' : r.status === 'Absent' ? `Absent on ${fmtDay(r.duty.start)}` : `Next duty ${fmtDay(r.duty.start)}`}</span></span> : <span className="text-muted">No duty in the next 3 days</span>) },
          { key: 'designation', label: 'Role' }, { key: 'unit', label: 'Ward' },
        ]} />
      </Card>
    </div>
  )
}
