import { BrainCircuit } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChartCard, DonutChart, GroupedColumns, RankedBars, SERIES } from '../components/charts'
import { Button, Card, DataTable, DateInput, Empty, Loadable, PageHeader, Select, StatRow, StatusBadge, Tabs } from '../components/ui'
import StaffList from '../components/StaffList'
import WardPicker from '../components/WardPicker'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { fmtDay, fmtDayTime, fmtMoney, fmtMonth, fmtTime } from '../services/format'

export default function Staffing() {
  const { scope, hospitals } = useApp()
  const navigate = useNavigate()
  const [day, setDay] = useState('')
  const [shift, setShift] = useState('')
  const [search, setSearch] = useState('')
  const [tab, setTab] = useState('staff')
  const staffing = useApi('/api/dashboard/staffing', scope)
  const duty = useApi('/api/staff/duty', scope)
  const budget = useApi('/api/staff/budget', scope)
  const shortages = useApi('/api/staff/shortages', scope)
  const rosters = useApi('/api/staff/rosters', { ...scope, shift_date: day, shift_type: shift })
  const t = staffing.data?.totals
  const b = budget.data
  const money = (n, compact = true) => fmtMoney(n, b?.currency, compact)
  const ask = (question) => navigate('/agents', { state: { question } })
  const unit = hospitals.flatMap((h) => h.units.map((u) => ({ ...u, hospital: h.hospital_id }))).find((u) => u.unit_id === scope.unit_id)
  const gapQuestion = unit ? `Do we have enough qualified nurses in ${unit.unit_name} (${unit.unit_id}) for the next shift?` : 'Which departments are short of nurses on the next shift?'
  return (
    <>
      <PageHeader title="Staffing" description="Who is working, where nurses are short and what cover costs.">
        <Button variant="primary" icon={BrainCircuit} onClick={() => ask(gapQuestion)}>Ask the agents</Button>
      </PageHeader>
      <WardPicker />
      <StatRow items={[{ label: 'Total staff', value: t?.staff }, { label: 'On duty now', value: t?.on_duty }, { label: 'Absent (sick or leave)', value: t?.absent }, { label: 'Nurses short, next shift', value: t?.gap }]}
        note={t && b && `${t.available} off duty and not absent, ${t.icu_qualified} ICU-qualified. ${money(b.totals.spent_budget)} of ${money(b.totals.allocated_budget)} budget spent this month.`} />
      <div className="my-5"><Tabs value={tab} onChange={setTab} tabs={[['staff', 'Staff and timings'], ['short', 'Shortages'], ['team', 'Charts'], ['budget', 'Budget and overtime'], ['roster', 'Roster by date']]} /></div>
      {tab === 'staff' && <Loadable query={duty}>{(d) => <StaffList data={d} />}</Loadable>}
      {tab === 'short' && <div className="space-y-4">
      <Card title="Staffing shortages" subtitle={shortages.data ? `${shortages.data.shift} shift starting ${fmtDayTime(shortages.data.shift_start)}` : 'Next shift'} action={<Button size="sm" icon={BrainCircuit} onClick={() => ask('What is the estimated cost of additional staffing for the next shift?')}>Ask about cost</Button>}>
        <Loadable query={shortages}>{(d) => {
          const short = d.units.filter((u) => u.gap)
          return short.length ? <DataTable rowKey="unit_id" rows={short} columns={[
            { key: 'unit', label: 'Unit', render: (r) => <span className="font-medium">{r.unit}</span> }, { key: 'patients', label: 'Patients', align: 'right' }, { key: 'required', label: 'Required', align: 'right' }, { key: 'available_qualified', label: 'Qualified', align: 'right' }, { key: 'gap', label: 'Gap', align: 'right', render: (r) => <b className="font-semibold text-red-700">{r.gap}</b> },
            { key: 'absent', label: 'Absent', align: 'right' }, { key: 'not_qualified', label: 'No valid certification', render: (r) => r.not_qualified.map((n) => n.staff_name).join(', ') || 'None' },
            { key: 'cover', label: 'Can be asked to cover', render: (r) => r.cover_candidates.length ? r.cover_candidates.slice(0, 3).map((c) => `${c.staff_name}${c.overtime ? ' (overtime)' : ''}`).join(', ') : 'Nobody free, qualified and rested' },
            { key: 'ask', label: '', render: (r) => <Button size="sm" variant="ghost" icon={BrainCircuit} onClick={() => ask(`Do we have enough qualified nurses in ${r.unit_id} for the next shift?`)}>Investigate</Button> },
          ]} /> : <Empty>Every unit has enough qualified nurses for the next shift.</Empty>
        }}</Loadable>
      </Card>
        <ChartCard title="Required and available nurses" subtitle="Next shift, qualified nurses only" query={staffing} rows={(d) => d.next_shift.units} rowKey="unit_id" columns={[{ key: 'unit', label: 'Unit' }, { key: 'required', label: 'Required', align: 'right' }, { key: 'available_qualified', label: 'Available', align: 'right' }, { key: 'gap', label: 'Gap', align: 'right' }]}>
          {(rows) => <RankedBars rows={rows} labelKey="unit" valueKey="required" name="Required" second={{ key: 'available_qualified', name: 'Available', color: SERIES.orange }} />}
        </ChartCard>
      </div>}
      {tab === 'team' && <div className="grid gap-4 xl:grid-cols-2">
        <ChartCard title="Staff right now" subtitle="All roles" query={staffing} rows={(d) => [{ label: 'On duty', value: d.totals.on_duty, color: SERIES.blue }, { label: 'Off duty', value: d.totals.available, color: 'var(--series-rest)' }, { label: 'Absent', value: d.totals.absent, color: SERIES.orange }, { label: 'Not active', value: d.totals.staff - d.totals.on_duty - d.totals.available - d.totals.absent, color: 'var(--color-slate-300)' }].filter((p) => p.value)} rowKey="label" columns={[{ key: 'label', label: 'Status' }, { key: 'value', label: 'Staff', align: 'right' }]}>
          {(rows, d) => <DonutChart parts={rows} total={d.totals.staff} totalLabel="staff" />}
        </ChartCard>
        <ChartCard title="Staff by shift" subtitle="All roles, current and next shifts" query={staffing} rows={(d) => d.by_shift} rowKey="start" columns={[{ key: 'shift', label: 'Shift' }, { key: 'working', label: 'Working', align: 'right' }, { key: 'absent', label: 'Absent', align: 'right' }, { key: 'requested', label: 'Cover requested', align: 'right' }]}>
          {(rows) => <GroupedColumns rows={rows} xKey="shift" series={[{ key: 'working', name: 'Working', color: SERIES.blue }, { key: 'absent', name: 'Absent', color: SERIES.orange }]} />}
        </ChartCard>
        <ChartCard title="Staff by department" subtitle="All roles: on duty now, and off duty but not absent" className="xl:col-span-2" query={staffing} rows={(d) => d.by_department} rowKey="unit_id" columns={[{ key: 'unit', label: 'Department' }, { key: 'total', label: 'Total', align: 'right' }, { key: 'on_duty', label: 'On duty', align: 'right' }, { key: 'off_duty', label: 'Off duty', align: 'right' }]}>
          {(rows) => <RankedBars rows={rows} labelKey="unit" valueKey="on_duty" name="On duty" second={{ key: 'off_duty', name: 'Off duty', color: 'var(--series-rest)' }} />}
        </ChartCard>
      </div>}
      {tab === 'budget' && <div className="grid gap-4 xl:grid-cols-2">
        <ChartCard title="Budget used by unit" subtitle={b ? `${fmtMonth(b.month)}: ${money(b.totals.allocated_budget)} allocated, ${money(b.totals.spent_budget)} spent` : ''} query={budget} rows={(d) => d.units} rowKey="unit_id" columns={[{ key: 'unit', label: 'Unit' }, { key: 'allocated', label: 'Allocated', align: 'right', render: (r) => money(r.allocated, false) }, { key: 'spent', label: 'Spent', align: 'right', render: (r) => money(r.spent, false) }, { key: 'remaining', label: 'Remaining', align: 'right', render: (r) => money(r.remaining, false) }]}>
          {(rows) => <RankedBars rows={rows} labelKey="unit" valueKey="used_pct" name="Budget used" format={(v) => `${v}%`} max={100} />}
        </ChartCard>
        <ChartCard title="Overtime cost" subtitle="Spend against the overtime budget, by month" query={budget} rows={(d) => d.overtime_trend} rowKey="month" columns={[{ key: 'month', label: 'Month', render: (r) => fmtMonth(r.month) }, { key: 'overtime_spent', label: 'Spent', align: 'right', render: (r) => money(r.overtime_spent, false) }, { key: 'overtime_budget', label: 'Budget', align: 'right', render: (r) => money(r.overtime_budget, false) }]}>
          {(rows) => <GroupedColumns rows={rows} xKey="month" xFormat={fmtMonth} format={money} series={[{ key: 'overtime_spent', name: 'Spent', color: SERIES.blue }, { key: 'overtime_budget', name: 'Budget', color: SERIES.orange }]} />}
        </ChartCard>
        <ChartCard title="Overtime shifts" subtitle="Rostered overtime shifts per day, last 14 days" query={staffing} rows={(d) => d.overtime_shifts} rowKey="date" columns={[{ key: 'date', label: 'Day', render: (r) => fmtDay(r.date) }, { key: 'shifts', label: 'Overtime shifts', align: 'right' }]}>
          {(rows) => <GroupedColumns rows={rows} xKey="date" xFormat={fmtDay} series={[{ key: 'shifts', name: 'Overtime shifts', color: SERIES.blue }]} />}
        </ChartCard>
      </div>}
      {tab === 'roster' && (
      <Card title="Staff roster" subtitle="Names are fictional" action={
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-xs font-medium text-muted">Find a person<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name or role" className="h-10 w-40 rounded-full border border-line transition hover:border-[#b3a4f5] px-2.5 text-sm text-ink" /></label>
          <DateInput label="Date" value={day} onChange={(e) => setDay(e.target.value)} />
          <Select label="Shift" value={shift} onChange={(e) => setShift(e.target.value)} options={[['', 'All shifts'], ['Morning', 'Morning'], ['Evening', 'Evening'], ['Night', 'Night']]} />
        </div>}>
        <Loadable query={rosters}>{(d) => {
          const q = search.trim().toLowerCase()
          const rows = d.rows.filter((r) => !q || `${r.staff_name} ${r.designation}`.toLowerCase().includes(q))
          return <DataTable key={`${q}${day}${shift}${scope.unit_id}${scope.hospital_id}`} rowKey="roster_id" rows={rows} pageSize={12} empty="No roster entries match. The roster covers 30 days back and 3 days ahead of the dataset." columns={[
            { key: 'staff_name', label: 'Name', render: (r) => <span className="font-medium">{r.staff_name}</span> }, { key: 'designation', label: 'Role' }, { key: 'unit', label: 'Unit' }, { key: 'shift_type', label: 'Shift', render: (r) => <span className="whitespace-nowrap">{r.shift_type}, {fmtTime(r.start_time)} to {fmtTime(r.end_time)}</span> },
            { key: 'skills', label: 'Skills', render: (r) => r.skills.join(', ') }, { key: 'is_overtime', label: 'Overtime', render: (r) => (r.is_overtime ? 'Yes' : 'No') }, { key: 'roster_status', label: 'Status', render: (r) => <StatusBadge status={r.roster_status} /> },
          ]} />
        }}</Loadable>
      </Card>
      )}
    </>
  )
}
