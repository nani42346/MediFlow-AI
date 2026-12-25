import { Activity, AlertTriangle, ArrowRight, BedDouble, BedSingle, CheckCircle2, Clock, Gauge, LogOut, ShieldAlert, Siren, UserMinus, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChartCard, DonutChart, GroupedColumns, SERIES, TargetColumns, TrendLines } from '../components/charts'
import FixAlert from '../components/FixAlert'
import { Button, Card, Empty, ErrorState, KpiCard, KpiSkeletons, Loadable, PageHeader, StatusBadge } from '../components/ui'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { fmtDay, fmtDayTime, fmtFull, INTENTS } from '../services/format'
import { canOpen } from '../services/roles'

const ICONS = { operational: BedDouble, occupied: BedSingle, available: CheckCircle2, occupancy: Gauge, ed_waiting: Siren, ed_boarding: Clock, delayed: LogOut, staff_gap: UserMinus }
const LEVELS = { critical: ['bg-red-50 text-red-800 ring-red-200', ShieldAlert], warning: ['bg-amber-50 text-amber-900 ring-amber-200', AlertTriangle], normal: ['bg-emerald-50 text-emerald-800 ring-emerald-200', CheckCircle2] }

/** Most serious alerts first. Each one has a button that starts its fix. */
function AlertList({ alerts }) {
  const { user } = useApp()
  const [all, setAll] = useState(false)
  if (!alerts.length) return <Empty icon={CheckCircle2}>Nothing needs attention.</Empty>
  const sorted = [...alerts].sort((a, b) => (a.severity === 'critical' ? 0 : 1) - (b.severity === 'critical' ? 0 : 1))
  return (
    <>
      <ul className="-my-1 divide-y divide-line/70">
        {(all ? sorted : sorted.slice(0, 5)).map((a) => (
          <li key={a.title} className="-mx-2 flex items-start gap-2.5 rounded-lg px-2 py-2.5 transition-colors hover:bg-slate-100">
            {a.severity === 'critical' ? <XCircle size={16} className="mt-0.5 shrink-0 text-red-700" aria-label="Critical" /> : <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-600" aria-label="Warning" />}
            {canOpen(user, a.link) ? <Link to={a.link} className="min-w-0 flex-1 text-[13px]"><span className="font-medium hover:underline">{a.title}</span><span className="block text-muted">{a.detail}</span></Link> : <p className="min-w-0 flex-1 text-[13px]"><span className="font-medium">{a.title}</span><span className="block text-muted">{a.detail}</span></p>}
            <FixAlert alert={a} />
          </li>
        ))}
      </ul>
      {alerts.length > 5 && <Button size="sm" variant="ghost" className="mt-2" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${alerts.length}`}</Button>}
    </>
  )
}

export const occupancyColumns = [{ key: 'label', label: 'Unit' }, { key: 'occupied', label: 'Occupied', align: 'right' }, { key: 'operational_beds', label: 'Operational', align: 'right' }, { key: 'ready', label: 'Ready', align: 'right' }, { key: 'occupancy_pct', label: 'Occupancy %', align: 'right' }]
export const occupancyRows = (d) => d.units.map((u) => ({ ...u, label: `${u.unit_name} (${u.hospital_id})` }))

export function OccupancyChart({ query, className }) {
  return (
    <ChartCard title="Occupancy by unit" subtitle="Occupied share of operational beds" query={query} className={className} rows={occupancyRows} rowKey="unit_id" columns={occupancyColumns}>
      {(rows, d) => <TargetColumns rows={rows} labelKey="label" valueKey="occupancy_pct" name="Occupancy" target={d.thresholds.target_occupancy_pct} />}
    </ChartCard>
  )
}
/** Line chart of how full the hospitals were each day. */
export function OccupancyTrend({ query, className }) {
  return (
    <ChartCard title="Occupancy trend" subtitle="Share of beds occupied each day, last 14 days" query={query} className={className} rows={(d) => d.history} rowKey="date" columns={[{ key: 'date', label: 'Day', render: (r) => fmtDay(r.date) }, { key: 'occupancy_pct', label: 'Occupancy %', align: 'right' }]}>
      {(rows, d) => {
        const target = d.thresholds.target_occupancy_pct
        const low = Math.max(0, Math.floor((Math.min(target, ...rows.map((r) => r.occupancy_pct)) - 5) / 10) * 10)
        return <TrendLines rows={rows} xKey="date" xFormat={fmtDay} format={(v) => `${v}%`} height={250} domain={[low, 100]} reference={{ value: target, label: `Target ${target}%` }} series={[{ key: 'occupancy_pct', name: 'Occupancy', color: SERIES.blue }]} />
      }}
    </ChartCard>
  )
}
export function FlowChart({ query, className }) {
  return (
    <ChartCard title="Admissions and discharges" subtitle="Per 24 hours, last 14 days" query={query} className={className} rows={(d) => d.daily} rowKey="date" columns={[{ key: 'date', label: 'Day', render: (r) => fmtDay(r.date) }, { key: 'admissions', label: 'Admissions', align: 'right' }, { key: 'discharges', label: 'Discharges', align: 'right' }, { key: 'transfers', label: 'Transfers', align: 'right' }]}>
      {(rows) => <GroupedColumns rows={rows} xKey="date" xFormat={fmtDay} series={[{ key: 'admissions', name: 'Admissions', color: SERIES.blue }, { key: 'discharges', name: 'Discharges', color: SERIES.orange }]} />}
    </ChartCard>
  )
}
export function EdTrendChart({ query, className }) {
  return (
    <ChartCard title="ED patients waiting" subtitle="Every 6 hours, last 3 days" query={query} className={className} rows={(d) => d.ed_trend} rowKey="time" columns={[{ key: 'time', label: 'Time', render: (r) => fmtDayTime(r.time) }, { key: 'boarding', label: 'Waiting for a bed', align: 'right' }, { key: 'waiting', label: 'Waiting for assessment', align: 'right' }]}>
      {(rows) => <TrendLines rows={rows} xKey="time" xFormat={fmtDayTime} series={[{ key: 'boarding', name: 'Waiting for a bed', color: SERIES.blue }, { key: 'waiting', name: 'Waiting for assessment', color: SERIES.orange }]} />}
    </ChartCard>
  )
}

export default function Overview() {
  const { scope } = useApp()
  const overview = useApi('/api/dashboard/overview', scope)
  const occupancy = useApi('/api/dashboard/occupancy', scope)
  const flow = useApi('/api/dashboard/patient-flow', scope)
  const d = overview.data
  const [style, Icon] = LEVELS[d?.operational_status.level] ?? ['bg-slate-100 text-slate-600 ring-slate-200', Activity]
  const card = (k) => <KpiCard key={k.key} icon={ICONS[k.key]} label={k.label} value={k.value} unit={k.unit} delta={k.delta} deltaLabel={k.delta_label} goodDirection={k.good_direction} note={k.note} />
  const main = (k) => ['available', 'occupancy', 'ed_waiting', 'staff_gap'].includes(k.key)
  return (
    <>
      <PageHeader title="Overview" description="How the hospitals are doing right now.">
        <span className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold ring-1 ${style}`}><Icon size={17} />{d?.operational_status.label ?? 'Checking status'}</span>
      </PageHeader>
      {overview.error && !d ? <Card><ErrorState message={overview.error} onRetry={overview.reload} /></Card> : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{d ? d.kpis.filter(main).map(card) : <KpiSkeletons count={4} />}</div>
          {d && <details className="mt-3"><summary className="w-fit text-sm font-medium text-teal-brand hover:underline">More figures</summary><div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">{d.kpis.filter((k) => !main(k)).map(card)}</div></details>}
        </>
      )}
      <div className="mt-4 grid items-start gap-4 xl:grid-cols-2">
        <Card title="Needs attention"><Loadable query={overview}>{(x) => <AlertList alerts={x.alerts} />}</Loadable></Card>
        <Card title="Recent questions" action={<Link to="/agents" className="flex items-center gap-1 text-[13px] font-medium text-teal-brand hover:underline">Ask a question<ArrowRight size={14} /></Link>}>
          <Loadable query={overview}>{(x) => x.recent_investigations.length ? (
            <ul className="-my-1 divide-y divide-line/70">{x.recent_investigations.map((i) => (
              <li key={i.investigation_id}><Link to={`/agents?id=${i.investigation_id}`} className="group flex items-start justify-between gap-3 py-2.5"><span className="min-w-0 text-sm"><span className="font-medium group-hover:underline">{i.question}</span><span className="block text-xs text-muted">{INTENTS[i.intent] ?? 'Not classified'}, {fmtFull(i.created_at)}</span></span><StatusBadge status={i.status} /></Link></li>
            ))}</ul>) : <Empty>No investigations yet. Ask a question to start one.</Empty>}</Loadable>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <ChartCard title="Bed status" subtitle="All beds now" className="xl:col-span-2" query={overview} rows={(x) => x.bed_status} rowKey="status" columns={[{ key: 'status', label: 'Status' }, { key: 'count', label: 'Beds', align: 'right' }]}>
          {(rows) => {
            const blocked = rows.slice(2)
            return <DonutChart total={rows.reduce((n, r) => n + r.count, 0)} totalLabel="beds" parts={[{ label: 'Occupied', value: rows[0].count, color: SERIES.blue }, { label: 'Vacant but blocked', value: blocked.reduce((n, r) => n + r.count, 0), color: SERIES.orange, children: blocked.map((r) => ({ label: r.status, value: r.count })) }, { label: 'Ready for admission', value: rows[1].count, color: SERIES.aqua }]} />
          }}
        </ChartCard>
        <OccupancyTrend query={occupancy} className="xl:col-span-3" />
      </div>
      <OccupancyChart query={occupancy} className="mt-4" />
      <div className="mt-4 grid gap-4 xl:grid-cols-2"><FlowChart query={flow} /><EdTrendChart query={flow} /></div>
      {d?.data_quality?.length > 0 && (
        <details className="mt-4 panel rounded-xl bg-surface px-5 py-3 text-sm"><summary className="font-medium">Data quality: {d.data_quality.length} known issues in the source data</summary>
          <ul className="mt-2 space-y-1 text-[13px] text-muted">{d.data_quality.map((q) => <li key={q.dataset + q.issue}>{q.issue} ({q.count}, {q.dataset}). {q.action}.</li>)}</ul>
        </details>
      )}
    </>
  )
}
