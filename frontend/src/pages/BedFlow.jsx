import { AlertTriangle } from 'lucide-react'
import { useState } from 'react'
import BedMap from '../components/BedMap'
import { ChartCard, RankedBars, SERIES } from '../components/charts'
import { Button, Card, DataTable, DateInput, Empty, Loadable, Modal, PageHeader, Select, StatRow, StatusBadge, Tabs } from '../components/ui'
import WardPicker from '../components/WardPicker'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { fmtDayTime } from '../services/format'
import { FlowChart, OccupancyChart } from './Overview'

const STATUSES = ['Available', 'Occupied', 'Cleaning', 'Maintenance', 'Isolation Hold', 'Reserved']

function BedDetail({ id, onClose }) {
  const bed = useApi(`/api/beds/${id}`)
  return (
    <Modal title={`Bed ${id}`} onClose={onClose}>
      <Loadable query={bed}>{(b) => (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2 text-sm"><StatusBadge status={b.readiness} />{b.unit_name}, {b.bed_type}{b.blocked_reason && b.readiness === 'Blocked' && <span className="text-muted">{b.blocked_reason}</span>}</div>
          {b.estimated_ready_time && <p className="mb-4 text-sm text-muted">Expected ready: {fmtDayTime(b.estimated_ready_time)}</p>}
          <h3 className="mb-2 text-sm font-semibold">Status history</h3>
          <ol className="space-y-2 text-[13px]">{b.history.map((h, i) => <li key={i} className="flex items-center gap-3"><span className="w-28 shrink-0 text-muted">{fmtDayTime(h.at)}</span><StatusBadge status={h.status} /><span className="text-muted">{h.reason}{h.source !== 'dataset' && ' (simulated)'}</span></li>)}</ol>
        </>
      )}</Loadable>
    </Modal>
  )
}

export default function BedFlow() {
  const { scope, health } = useApp()
  const [status, setStatus] = useState('')
  const [readiness, setReadiness] = useState('')
  const [day, setDay] = useState('')
  const [open, setOpen] = useState(null)
  const [tab, setTab] = useState('map')
  const beds = useApi('/api/beds', { ...scope, status, readiness, as_of: day })
  const map = useApi('/api/beds', scope)
  const occupancy = useApi('/api/dashboard/occupancy', scope)
  const flow = useApi('/api/dashboard/patient-flow', scope)
  const ed = useApi('/api/patient-flow/ed', scope)
  const discharges = useApi('/api/patient-flow/discharges', scope)
  const ready = useApi('/api/beds/readiness', scope)
  const s = beds.data?.summary
  const reason = (k) => s && (s.blocked_by_reason[k] ?? 0)
  const today = health?.simulation.data_clock?.slice(0, 10)
  const historic = beds.data?.historic
  return (
    <>
      <PageHeader title="Beds and flow" description="A vacant bed is not always a ready bed." />
      <WardPicker />
      <StatRow items={[{ label: 'Total beds', value: s?.total_beds }, { label: 'Occupied', value: s?.occupied }, { label: 'Vacant but blocked', value: s?.blocked }, { label: 'Ready for a patient', value: s?.ready }]}
        note={s && `${s.vacant} beds are vacant. ${s.blocked} are blocked: ${reason('Awaiting cleaning')} waiting for cleaning, ${reason('Maintenance')} under maintenance, ${reason('Isolation hold')} on isolation hold, ${reason('Reserved')} reserved, ${reason('Records disagree')} with unclear records. ${s.isolation_beds} beds are in isolation units.`} />
      <div className="my-5"><Tabs value={tab} onChange={setTab} tabs={[['map', 'Bed map'], ['stuck', 'Where patients wait'], ['beds', 'Bed list'], ['late', 'Late discharges'], ['trends', 'Occupancy and trends']]} /></div>
      {tab === 'map' && <Loadable query={map}>{(d) => <BedMap beds={d.beds} onOpen={setOpen} />}</Loadable>}
      {tab === 'stuck' && <div className="space-y-4">
      <Card title="Flow bottlenecks" subtitle="Units where waiting patients outnumber ready beds">
        <Loadable query={ed} height="h-32">{(d) => d.bottlenecks.length ? (
          <DataTable rowKey="unit_id" rows={d.bottlenecks} pageSize={8} columns={[
            { key: 'unit', label: 'Unit', render: (r) => <span className="flex items-center gap-1.5 font-medium">{r.longest_hours > d.limits.critical_hours && <AlertTriangle size={14} className="text-red-700" aria-label="Over the critical boarding limit" />}{r.unit}</span> },
            { key: 'boarding', label: 'ED patients waiting', align: 'right' }, { key: 'ready_beds', label: 'Ready beds', align: 'right' }, { key: 'blocked_beds', label: 'Blocked beds', align: 'right' }, { key: 'delayed_discharges', label: 'Delayed discharges', align: 'right' },
            { key: 'longest_hours', label: 'Longest wait', align: 'right', render: (r) => `${r.longest_hours} h` },
          ]} />) : <Empty>No bottlenecks: every waiting patient has a ready bed in the right unit.</Empty>}</Loadable>
      </Card>
        <ChartCard title="ED boarding by unit needed" subtitle="Patients waiting and beds ready for them" query={ed} rows={(d) => d.demand_by_unit} rowKey="unit_id" empty="No emergency patients are waiting for a bed." columns={[{ key: 'unit', label: 'Unit' }, { key: 'boarding', label: 'Waiting', align: 'right' }, { key: 'ready_beds', label: 'Ready', align: 'right' }, { key: 'longest_hours', label: 'Longest wait (h)', align: 'right' }]}>
          {(rows, d) => <><p className="mb-3 text-[13px] text-muted">{d.boarding_count} waiting, {d.average_boarding_hours} h on average. {d.over_alert_limit} over {d.limits.alert_hours} h and {d.over_critical_limit} over {d.limits.critical_hours} h.</p><RankedBars rows={rows} labelKey="unit" valueKey="boarding" name="Waiting patients" second={{ key: 'ready_beds', name: 'Ready beds', color: SERIES.aqua }} /></>}
        </ChartCard>
      </div>}
      {tab === 'beds' && <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <Select label="Bed status" value={status} onChange={(e) => setStatus(e.target.value)} options={[['', 'Any status'], ...STATUSES.map((x) => [x, x])]} />
        <Select label="Readiness" value={readiness} onChange={(e) => setReadiness(e.target.value)} options={[['', 'Any'], ['Ready', 'Ready'], ['Blocked', 'Vacant but blocked'], ['Occupied', 'Occupied']]} />
        <DateInput label="Beds on date" value={day} max={today} onChange={(e) => setDay(e.target.value)} />
        {(status || readiness || day) && <Button variant="ghost" onClick={() => { setStatus(''); setReadiness(''); setDay('') }}>Clear</Button>}
      </div>
      {historic && <p className="mb-3 rounded-lg bg-blue-50 px-4 py-2.5 text-sm text-blue-900">The bed counts and bed table show the end of {day}{s?.no_history ? `. ${s.no_history} beds have no history for that day (emergency bays keep current status only)` : ''}.</p>}
      <Card title="Beds" subtitle={beds.data ? `${beds.data.count} beds match. Select a row to see its history.` : 'Loading beds'}>
        <Loadable query={beds}>{(d) => <DataTable key={`${status}${readiness}${day}${scope.unit_id}${scope.hospital_id}`} rowKey="bed_id" rows={d.beds} pageSize={12} onRowClick={(r) => setOpen(r.bed_id)} empty="No beds match these filters." columns={[
          { key: 'bed_id', label: 'Bed', render: (r) => <button type="button" className="whitespace-nowrap font-medium hover:underline">{r.bed_id}</button> }, { key: 'unit_name', label: 'Unit', render: (r) => `${r.unit_name} (${r.hospital_id})` }, { key: 'bed_type', label: 'Type' }, { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'cleaning_status', label: 'Cleaning' }, { key: 'maintenance_status', label: 'Maintenance' }, { key: 'readiness', label: 'Readiness', render: (r) => <StatusBadge status={r.readiness} /> }, { key: 'last_updated', label: 'Last updated', render: (r) => <span className="whitespace-nowrap">{fmtDayTime(r.last_updated)}</span> },
        ]} />}</Loadable>
      </Card>
      </div>}
      {tab === 'late' && <div className="grid gap-4 xl:grid-cols-2">
        <ChartCard title="Discharge delays by reason" subtitle="Bed hours lost so far" query={discharges} rows={(d) => d.by_reason} rowKey="reason" empty="No discharges are delayed." columns={[{ key: 'reason', label: 'Reason' }, { key: 'count', label: 'Patients', align: 'right' }, { key: 'bed_hours_lost', label: 'Bed hours', align: 'right' }]}>
          {(rows, d) => <><p className="mb-3 text-[13px] text-muted">{d.delayed_count} delayed now, {d.over_escalation_limit} past the escalation limit. {d.due_next_24h} more discharges are due in 24 hours.</p><RankedBars rows={rows} labelKey="reason" valueKey="bed_hours_lost" name="Bed hours lost" /></>}
        </ChartCard>
        <Card title="Delayed patients" subtitle="Longest delay first">
          <Loadable query={discharges}>{(d) => <DataTable rowKey="discharge_plan_id" rows={d.delayed} pageSize={7} empty="No discharges are delayed." columns={[
            { key: 'patient_id', label: 'Patient' }, { key: 'unit', label: 'Unit' }, { key: 'pending_task', label: 'Open task', render: (r) => <>{r.pending_task}{r.escalated && <span className="ml-1.5"><StatusBadge status="Requested" label="Escalated" /></span>}</> }, { key: 'hours_delayed', label: 'Delay', align: 'right', render: (r) => `${r.hours_delayed} h` },
          ]} />}</Loadable>
        </Card>
      </div>}
      {tab === 'trends' && <div className="grid gap-4 xl:grid-cols-2">
        <OccupancyChart query={occupancy} className="xl:col-span-2" />
        <FlowChart query={flow} />
        <ChartCard title="Bed turnaround" subtitle="Average hours from vacated to clean, last 14 days" query={ready} rows={(d) => d.turnaround} rowKey="unit_id" columns={[{ key: 'unit', label: 'Unit' }, { key: 'average_hours', label: 'Hours', align: 'right' }, { key: 'cleans', label: 'Cleans', align: 'right' }]}>
          {(rows) => <RankedBars rows={rows} labelKey="unit" valueKey="average_hours" name="Hours" />}
        </ChartCard>
      </div>}
      {open && <BedDetail id={open} onClose={() => setOpen(null)} />}
    </>
  )
}
