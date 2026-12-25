import { AlertTriangle, ArrowDown, ArrowUp, CheckCircle2, ChevronLeft, ChevronRight, CircleDashed, CircleSlash, Clock, Info, Loader2, Minus, X, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

export function Card({ title, subtitle, action, children, className = '', bodyClass = 'p-5' }) {
  return (
    <section className={`flex min-w-0 flex-col panel rounded-xl bg-surface ${className}`}>
      {title && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pt-5">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold tracking-tight text-ink">{title}</h2>
            {subtitle && <p className="mt-0.5 text-[13px] text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={`min-w-0 flex-1 ${bodyClass}`}>{children}</div>
    </section>
  )
}

export function PageHeader({ title, description, children }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[32px] font-semibold leading-tight tracking-tight text-ink">{title}</h1>
        <p className="mt-0.5 max-w-3xl text-sm text-muted">{description}</p>
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

const BUTTONS = {
  primary: 'bg-solid text-on-solid shadow-[0_8px_18px_-10px_rgba(31,22,89,0.9)] hover:bg-teal-brand disabled:bg-slate-300 disabled:shadow-none',
  dark: 'bg-solid text-on-solid hover:bg-navy-700 disabled:bg-slate-300',
  lime: 'bg-lime-brand text-navy-950 hover:bg-[#e2fa7f] hover:shadow-[0_0_24px_rgba(213,243,91,0.45)] disabled:opacity-60',
  outline: 'border border-line bg-surface text-ink hover:border-slate-400 hover:bg-slate-50 disabled:text-slate-400',
  danger: 'border border-red-200 bg-surface text-red-700 hover:bg-red-50 disabled:text-slate-400',
  ghost: 'text-muted hover:bg-slate-100 hover:text-ink disabled:text-slate-300',
}
export function Button({ variant = 'outline', icon: Icon, busy, size = 'md', children, className = '', ...props }) {
  const pad = size === 'sm' ? 'h-8 px-3 text-[13px]' : 'h-10 px-4 text-sm'
  return (
    <button type="button" className={`inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-full font-medium transition duration-200 enabled:hover:-translate-y-px enabled:active:scale-95 disabled:cursor-not-allowed ${pad} ${BUTTONS[variant]} ${className}`} {...props} disabled={props.disabled || busy}>
      {busy ? <Loader2 size={15} className="animate-spin" /> : Icon && <Icon size={15} />}
      {children}
    </button>
  )
}

const TONES = {
  good: 'bg-emerald-50 text-emerald-800', warn: 'bg-amber-50 text-amber-900', bad: 'bg-red-50 text-red-800', info: 'bg-blue-50 text-blue-800', neutral: 'bg-slate-100 text-slate-700',
}
const STATUS = {
  Completed: ['good', CheckCircle2], Approved: ['good', CheckCircle2], Ready: ['good', CheckCircle2], Available: ['good', CheckCircle2], 'On Duty': ['good', CheckCircle2], pass: ['good', CheckCircle2], completed: ['good', CheckCircle2],
  'Awaiting Approval': ['warn', Clock], Pending: ['warn', Clock], 'Needs Review': ['warn', AlertTriangle], needs_review: ['warn', AlertTriangle], 'Revision Requested': ['warn', AlertTriangle], Blocked: ['bad', XCircle], warn: ['warn', AlertTriangle],
  Cleaning: ['warn', Clock], Reserved: ['info', Clock], 'Isolation Hold': ['warn', AlertTriangle], Maintenance: ['bad', AlertTriangle], Draft: ['info', CircleDashed], Superseded: ['neutral', CircleSlash], Expired: ['bad', XCircle], 'Not Yet Effective': ['info', Clock],
  Failed: ['bad', XCircle], failed: ['bad', XCircle], fail: ['bad', XCircle], Rejected: ['bad', XCircle], 'Sick Leave': ['bad', XCircle], Running: ['info', Loader2], running: ['info', Loader2], waiting: ['neutral', Clock], skipped: ['neutral', CircleSlash],
  Requested: ['warn', Clock], Scheduled: ['info', Clock], Occupied: ['neutral', null], High: ['bad', null], Medium: ['warn', null], Low: ['neutral', null],
}
export const STATUS_WORDS = { needs_review: 'Needs review', completed: 'Completed', failed: 'Failed', running: 'Running', waiting: 'Waiting', skipped: 'Not needed', pass: 'Passed', warn: 'Warning', fail: 'Failed' }
export function StatusBadge({ status, label }) {
  const [tone, Icon] = STATUS[status] ?? ['neutral', null]
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {Icon && <Icon size={12} className={/running/i.test(status) ? 'animate-spin' : ''} />}
      {label ?? STATUS_WORDS[status] ?? status}
    </span>
  )
}

export function Skeleton({ className = 'h-4 w-full' }) {
  return <div className={`animate-pulse rounded-md bg-slate-200/80 ${className}`} />
}
export function ErrorState({ message, onRetry }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center gap-3 py-8 text-center">
      <AlertTriangle className="text-amber-600" size={22} />
      <p className="max-w-sm text-sm text-slate-700">{message}</p>
      {onRetry && <Button size="sm" onClick={onRetry}>Try again</Button>}
    </div>
  )
}
export function Empty({ children, icon: Icon = Info }) {
  return <div className="flex flex-col items-center gap-2 py-8 text-center text-sm text-muted"><Icon size={20} className="text-slate-400" /><p className="max-w-sm">{children}</p></div>
}
/** Shows loading, error or content for one useApi result. */
export function Loadable({ query, height = 'h-56', children }) {
  if (query.data) return children(query.data)
  if (query.error) return <ErrorState message={query.error} onRetry={query.reload} />
  return <Skeleton className={`w-full ${height}`} />
}

export function KpiCard({ icon: Icon, label, value, unit, delta, deltaLabel, goodDirection, note }) {
  const good = delta === 0 || !goodDirection ? null : (delta > 0) === (goodDirection === 'up')
  const Arrow = delta > 0 ? ArrowUp : delta < 0 ? ArrowDown : Minus
  return (
    <div className="panel lift rounded-xl bg-surface p-5">
      <div className="flex items-center gap-2.5">
        {Icon && <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-teal-50 text-teal-brand"><Icon size={16} /></span>}
        <p className="text-[13px] font-medium text-muted">{label}</p>
      </div>
      <p className="mt-3 text-[34px] font-semibold leading-none tracking-tight text-ink">{value ?? 'No data'}{value != null && unit && <span className="ml-0.5 text-base font-medium text-muted">{unit}</span>}</p>
      {delta != null && (
        <p className={`mt-2 flex items-center gap-1 text-xs font-medium ${good == null ? 'text-slate-600' : good ? 'text-emerald-700' : 'text-red-700'}`}>
          <Arrow size={13} />{delta === 0 ? 'No change' : `${Math.abs(delta)}${unit === '%' ? ' points' : unit ? ` ${unit}` : ''}`} <span className="font-normal text-muted">{deltaLabel}</span>
        </p>
      )}
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </div>
  )
}
export function KpiSkeletons({ count = 8 }) {
  return Array.from({ length: count }, (_, i) => <div key={i} className="panel rounded-xl bg-surface p-5"><Skeleton className="h-3.5 w-24" /><Skeleton className="mt-3 h-7 w-16" /><Skeleton className="mt-3 h-3 w-32" /></div>)
}
export function StatRow({ items, note }) {
  return (
    <><dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {items.map(({ label, value, hint }) => (
        <div key={label} className="panel lift rounded-xl bg-surface px-5 py-4" title={hint}>
          <dt className="text-xs font-medium text-muted">{label}</dt>
          <dd className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink">{value ?? <Skeleton className="h-6 w-12" />}</dd>
        </div>
      ))}
    </dl>{note && <p className="mt-3 px-1 text-[13px] text-muted">{note}</p>}</>
  )
}

/** Table with optional paging. columns: [{ key, label, render?, align? }] */
export function DataTable({ columns, rows, rowKey, pageSize = 10, onRowClick, empty = 'Nothing to show.' }) {
  const [page, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(rows.length / pageSize))
  const current = Math.min(page, pages - 1)
  if (!rows.length) return <Empty>{empty}</Empty>
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[13px]">
          <thead>
            <tr className="border-b border-line text-xs text-muted">
              {columns.map((c) => <th key={c.key} scope="col" className={`whitespace-nowrap px-3 py-2 font-medium ${c.align === 'right' ? 'text-right' : ''}`}>{c.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.slice(current * pageSize, (current + 1) * pageSize).map((r) => (
              <tr key={r[rowKey]} onClick={onRowClick && (() => onRowClick(r))} className={`group border-b border-line/70 transition-colors last:border-0 hover:bg-slate-100 ${onRowClick ? 'cursor-pointer' : ''}`}>
                {columns.map((c) => <td key={c.key} className={`px-3 py-3 align-top first:rounded-l-lg last:rounded-r-lg ${c.align === 'right' ? 'text-right tabular-nums' : ''} ${c.className ?? ''}`}>{c.render ? c.render(r) : r[c.key]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="mt-3 flex items-center justify-between text-xs text-muted">
          <span>{current * pageSize + 1} to {Math.min(rows.length, (current + 1) * pageSize)} of {rows.length}</span>
          <span className="flex items-center gap-1">
            <Button size="sm" variant="ghost" icon={ChevronLeft} aria-label="Previous page" disabled={!current} onClick={() => setPage(current - 1)} />
            Page {current + 1} of {pages}
            <Button size="sm" variant="ghost" icon={ChevronRight} aria-label="Next page" disabled={current >= pages - 1} onClick={() => setPage(current + 1)} />
          </span>
        </div>
      )}
    </div>
  )
}

const control = 'h-10 rounded-full border border-line bg-surface px-3.5 text-sm text-ink transition hover:border-[#b3a4f5] hover:shadow-[0_0_0_3px_rgba(179,164,245,0.25)]'
export function Select({ label, options, className = '', hideLabel, ...props }) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-xs font-medium text-muted">
      <span className={hideLabel ? 'sr-only' : ''}>{label}</span>
      <select className={`${control} ${className}`} {...props}>{options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select>
    </label>
  )
}
export function DateInput({ label, ...props }) {
  return <label className="flex flex-col gap-1 text-xs font-medium text-muted">{label}<input type="date" className={control} {...props} /></label>
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div role="tablist" className="no-bar flex w-fit max-w-full gap-1 overflow-x-auto overflow-y-hidden rounded-full bg-slate-100 p-1 ring-1 ring-line">
      {tabs.map(([key, label, count]) => (
        <button key={key} type="button" role="tab" aria-selected={value === key} onClick={() => onChange(key)} className={`whitespace-nowrap rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${value === key ? 'bg-solid text-on-solid' : 'text-muted hover:bg-surface hover:text-ink'}`}>
          {label}{count != null && <span className="ml-1.5 text-xs opacity-75">{count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Modal({ title, onClose, children, footer, wide }) {
  const ref = useRef(null)
  useEffect(() => {
    const before = document.activeElement
    ref.current?.focus()
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('keydown', onKey); before?.focus?.() }
  }, [onClose])
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/50 p-4 backdrop-blur-sm" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={`flex max-h-[88vh] w-full flex-col rounded-xl bg-surface shadow-2xl outline-none ${wide ? 'max-w-3xl' : 'max-w-md'}`}>
        <header className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h2 className="font-semibold">{title}</h2>
          <Button variant="ghost" size="sm" icon={X} aria-label="Close" onClick={onClose} />
        </header>
        <div className="overflow-y-auto p-5">{children}</div>
        {footer && <footer className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
      </div>
    </div>,
    document.body,
  )
}
