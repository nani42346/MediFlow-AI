import { Table2, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, LabelList, Cell, Line, LineChart, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Button, Card, DataTable, Empty, Loadable } from './ui'

/** Fixed series colours, checked for colour-blind separation. */
export const SERIES = { blue: 'var(--series-1)', orange: 'var(--series-2)', aqua: 'var(--series-3)' }
const AXIS = { fontSize: 12, fill: 'var(--color-muted)' }
const GRID = 'var(--grid)'

function ChartTooltip({ active, payload, label, format, labelFormat }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 font-medium text-ink">{labelFormat ? labelFormat(label) : label}</p>
      {payload.map((p) => (
        <p key={p.dataKey} className="flex items-center gap-1.5 text-slate-700">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color ?? p.fill }} />{p.name}: <b className="font-semibold text-ink">{format ? format(p.value) : p.value}</b>
        </p>
      ))}
    </div>
  )
}
function Legend({ series }) {
  return <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700">{series.map((s) => <span key={s.key} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />{s.name}</span>)}</div>
}

/** Card with a chart and a switch to the same data as a table. */
export function ChartCard({ title, subtitle, query, rows, columns, rowKey, children, className, height = 'h-60', empty = 'No data for this selection.' }) {
  const [table, setTable] = useState(false)
  return (
    <Card title={title} subtitle={subtitle} className={className} action={
      <Button size="sm" variant="ghost" icon={table ? TrendingUp : Table2} onClick={() => setTable(!table)} aria-pressed={table}>{table ? 'Chart' : 'Table'}</Button>
    }>
      <Loadable query={query} height={height}>
        {(data) => {
          const list = rows(data)
          if (!list.length) return <Empty>{empty}</Empty>
          return table ? <DataTable columns={columns} rows={list} rowKey={rowKey} pageSize={8} /> : children(list, data)
        }}
      </Loadable>
    </Card>
  )
}

/** Horizontal ranked bars. */
export function RankedBars({ rows, labelKey, valueKey, name, color = SERIES.blue, format = (v) => v, reference, max, second }) {
  const series = second ? [{ key: valueKey, name, color }, second] : [{ key: valueKey, name, color }]
  return (
    <>
      {second && <Legend series={series} />}
      <ResponsiveContainer width="100%" height={rows.length * (second ? 42 : 30) + (reference ? 40 : 26)}>
        <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 48, top: reference ? 16 : 0, bottom: 0 }} barGap={2}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" tick={AXIS} tickLine={false} axisLine={false} domain={[0, max ?? 'auto']} allowDecimals={false} tickFormatter={format} />
          <YAxis type="category" dataKey={labelKey} width={172} tick={{ ...AXIS, fill: 'var(--color-ink)' }} tickLine={false} axisLine={{ stroke: 'var(--color-slate-300)' }} interval={0} />
          <Tooltip cursor={{ fill: 'var(--color-slate-100)' }} content={<ChartTooltip format={format} />} />
          {series.map((s) => (
            <Bar key={s.key} activeBar={{ fillOpacity: 0.78 }} dataKey={s.key} name={s.name} fill={s.color} radius={[0, 7, 7, 0]} barSize={second ? 12 : 14} isAnimationActive={false}>
              <LabelList dataKey={s.key} position="right" formatter={format} style={{ fontSize: 12, fill: 'var(--color-ink)', stroke: 'var(--color-surface)', strokeWidth: 4, paintOrder: 'stroke' }} />
            </Bar>
          ))}
          {reference && <ReferenceLine x={reference.value} stroke="var(--color-muted)" strokeWidth={1.5} strokeDasharray="6 4" label={{ value: reference.label, position: 'top', fontSize: 11, fill: 'var(--color-muted)' }} />}
        </BarChart>
      </ResponsiveContainer>
    </>
  )
}

export function GroupedColumns({ rows, xKey, series, height = 240, xFormat, format, stacked }) {
  return (
    <>
      {series.length > 1 && <Legend series={series} />}
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} margin={{ left: -8, right: 4, top: 6 }} barGap={2}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey={xKey} tick={AXIS} tickLine={false} axisLine={{ stroke: 'var(--color-slate-300)' }} tickFormatter={xFormat} minTickGap={12} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} tickFormatter={format} width={format ? 64 : 44} />
          <Tooltip cursor={{ fill: 'var(--color-slate-100)' }} content={<ChartTooltip labelFormat={xFormat} format={format} />} />
          {series.map((s, i) => <Bar key={s.key} activeBar={{ fillOpacity: 0.78 }} dataKey={s.key} name={s.name} fill={s.color} maxBarSize={22} stackId={stacked ? 'a' : undefined} stroke={stacked ? 'var(--color-surface)' : undefined} strokeWidth={stacked ? 1 : 0} radius={!stacked || i === series.length - 1 ? [4, 4, 0, 0] : 0} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </>
  )
}

export function TrendLines({ rows, xKey, series, height = 240, xFormat, format, domain, area, reference }) {
  const Chart = area ? AreaChart : LineChart
  return (
    <>
      {series.length > 1 && <Legend series={series} />}
      <ResponsiveContainer width="100%" height={height}>
        <Chart data={rows} margin={{ left: -8, right: 10, top: 6 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey={xKey} tick={AXIS} tickLine={false} axisLine={{ stroke: 'var(--color-slate-300)' }} tickFormatter={xFormat} minTickGap={24} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} domain={domain} allowDecimals={false} tickFormatter={format} width={44} />
          <Tooltip cursor={{ stroke: 'var(--color-slate-400)' }} content={<ChartTooltip labelFormat={xFormat} format={format} />} />
          {reference && <ReferenceLine y={reference.value} stroke="var(--color-muted)" strokeDasharray="6 4" label={{ value: reference.label, position: 'insideBottomLeft', fontSize: 11, fill: 'var(--color-muted)' }} />}
          {series.map((s) => area
            ? <Area key={s.key} dataKey={s.key} name={s.name} stroke={s.color} fill={s.color} type="monotone" fillOpacity={0.1} strokeWidth={2.5} activeDot={{ r: 4, stroke: 'var(--color-surface)', strokeWidth: 2 }} isAnimationActive={false} />
            : <Line key={s.key} dataKey={s.key} name={s.name} stroke={s.color} type="monotone" strokeWidth={2.5} dot={false} activeDot={{ r: 4, stroke: 'var(--color-surface)', strokeWidth: 2 }} isAnimationActive={false} />)}
        </Chart>
      </ResponsiveContainer>
    </>
  )
}

/** Ring chart: one whole split into a few parts, with the total in the middle. */
export function DonutChart({ parts, total, totalLabel }) {
  const shown = parts.filter((p) => p.value)
  const sum = shown.reduce((n, p) => n + p.value, 0)
  if (!sum) return <Empty>No data for this selection.</Empty>
  const share = (v) => `${Math.round((1000 * v) / sum) / 10}%`
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-5">
      <div className="relative h-52 w-52 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={shown} dataKey="value" nameKey="label" innerRadius="72%" outerRadius="98%" startAngle={90} endAngle={-270} paddingAngle={3} cornerRadius={7} stroke="none" isAnimationActive={false}>
              {shown.map((p) => <Cell key={p.label} fill={p.color} />)}
            </Pie>
            <Tooltip wrapperStyle={{ zIndex: 10 }} content={({ active, payload }) => (active && payload?.length ? <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-lg">{payload[0].name}: <b className="font-semibold">{payload[0].value}</b> ({share(payload[0].value)})</div> : null)} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center"><span className="text-[34px] font-semibold leading-none tracking-tight">{total}</span><span className="mt-1 text-xs text-muted">{totalLabel}</span></div>
      </div>
      <ul className="min-w-44 flex-1 space-y-2.5 text-sm">
        {parts.map((p) => (
          <li key={p.label}>
            <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: p.color }} />{p.label}<b className="ml-auto pl-3 font-semibold tabular-nums">{p.value}</b><span className="w-12 text-right text-xs tabular-nums text-muted">{share(p.value)}</span></div>
            {p.children?.map((c) => <div key={c.label} className="ml-[18px] mt-1 flex text-xs text-muted">{c.label}<span className="ml-auto mr-12 tabular-nums">{c.value}</span></div>)}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Unit name on up to three short lines under its column. */
function UnitTick({ x, y, payload }) {
  const lines = payload.value.split(' ').reduce((all, word) => {
    const last = all[all.length - 1]
    if (last && `${last} ${word}`.length <= 11) all[all.length - 1] = `${last} ${word}`
    else all.push(word)
    return all
  }, [])
  return <text x={x} y={y + 6} textAnchor="middle" fontSize={11.5} fill="var(--color-muted)">{lines.map((l, i) => <tspan key={i} x={x} dy={i ? 14 : 8}>{l}</tspan>)}</text>
}

/** Percentage columns on a soft track. Columns above the target get a different colour. */
export function TargetColumns({ rows, labelKey, valueKey, name, target }) {
  const over = (r) => r[valueKey] > target
  return (
    <>
      <Legend series={[{ key: 'over', name: `Above the ${target}% target`, color: SERIES.orange }, { key: 'ok', name: 'Within target', color: SERIES.blue }]} />
      <div className="overflow-x-auto">
        <div style={{ minWidth: rows.length * 74 }}>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={rows} margin={{ left: -8, right: 4, top: 24, bottom: 4 }}>
              <XAxis dataKey={labelKey} tick={<UnitTick />} tickLine={false} axisLine={false} interval={0} height={62} />
              <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tick={AXIS} tickLine={false} axisLine={false} tickFormatter={(v) => `${v}%`} width={52} />
              <Tooltip cursor={false} content={<ChartTooltip format={(v) => `${v}%`} />} />
              <Bar dataKey={valueKey} name={name} maxBarSize={38} radius={10} background={{ fill: 'var(--color-slate-100)', radius: 10 }} isAnimationActive={false} activeBar={{ fillOpacity: 0.8 }}>
                {rows.map((r) => <Cell key={r[labelKey]} fill={over(r) ? SERIES.orange : SERIES.blue} />)}
                <LabelList dataKey={valueKey} position="top" formatter={(v) => `${v}%`} style={{ fontSize: 12, fontWeight: 600, fill: 'var(--color-ink)', stroke: 'var(--color-surface)', strokeWidth: 3, paintOrder: 'stroke' }} />
              </Bar>
              <ReferenceLine y={target} stroke="var(--color-ink)" strokeWidth={1.5} strokeDasharray="5 5" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </>
  )
}
