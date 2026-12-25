import { AlertTriangle, BedDouble, Bell, BrainCircuit, CheckCircle2, ChevronDown, ChevronsLeft, ChevronsRight, ClipboardCheck, Eye, FastForward, Inbox, LayoutDashboard, Lock, LogOut, Menu, Moon, RefreshCw, RotateCcw, ScrollText, ShieldCheck, Sun, Users, X, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import AgentCompanion from '../components/AgentCompanion'
import ErrorBoundary from '../components/ErrorBoundary'
import FixAlert from '../components/FixAlert'
import { Button, Modal, Select } from '../components/ui'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { post, readError } from '../services/api'
import { fmtFull } from '../services/format'
import { canOpen, PAGE_NAMES } from '../services/roles'

const NAV = [
  ['/agents', 'Ask the agents', BrainCircuit], ['/overview', 'Overview', LayoutDashboard], ['/bed-flow', 'Beds and flow', BedDouble],
  ['/staffing', 'Staffing', Users], ['/policies', 'Policies', ScrollText], ['/inbox', 'Department inbox', Inbox], ['/reports', 'Reports', ClipboardCheck],
]

/** Name that appears beside a menu icon on hover. */
function Tip({ children }) {
  return <span aria-hidden="true" className="pointer-events-none absolute left-[calc(100%+14px)] z-50 -translate-x-1 whitespace-nowrap rounded-full bg-solid px-3 py-1.5 text-xs font-medium text-on-solid opacity-0 shadow-lg transition duration-200 group-hover:translate-x-0 group-hover:opacity-100 group-focus-visible:opacity-100">{children}</span>
}

function Sidebar({ collapsed, setCollapsed, mobileOpen, close }) {
  const narrow = collapsed && !mobileOpen
  const { theme, setTheme, user } = useApp()
  const dark = theme === 'dark'
  const themeLabel = dark ? 'Light mode' : 'Dark mode'
  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-navy-950/50 lg:hidden" onClick={close} />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex flex-col rail text-[#e0dbf2] transition-[width,transform] duration-200 lg:sticky lg:top-6 lg:my-6 lg:ml-6 lg:h-[calc(100vh-3rem)] lg:shrink-0 lg:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} ${narrow ? 'w-[68px] rounded-full' : 'w-60 rounded-r-[2rem] lg:rounded-[2rem]'}`}>
        <Link to="/" aria-label="MediFlow AI landing page" className={`flex items-center gap-2.5 px-[18px] ${narrow ? 'h-20 pt-2' : 'h-20'}`}>
          <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-full" />
          {!narrow && <div className="min-w-0 leading-tight"><p className="truncate font-semibold text-white">MediFlow AI</p><p className="truncate text-xs text-[#b9afe6]">Hospital capacity planner</p></div>}
        </Link>
        <nav aria-label="Main" className={`mt-2 flex-1 space-y-2 ${narrow ? 'px-2.5' : 'px-3'}`}>
          {NAV.filter(([to]) => canOpen(user, to)).map(([to, label, Icon]) => (
            <NavLink key={to} to={to} onClick={close} aria-label={label}
              className={({ isActive }) => `group relative flex h-12 items-center gap-3 rounded-full text-sm transition duration-200 ${narrow ? 'justify-center' : 'px-4'} ${isActive ? 'orb font-semibold text-navy-950' : 'text-[#cfc6f5] hover:bg-white/12 hover:text-white'}`}>
              <Icon size={19} className="shrink-0 transition-transform duration-200 group-hover:scale-110" />
              {narrow ? <Tip>{label}</Tip> : <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>
        {!narrow && <p className="px-6 pb-3 text-xs leading-5 text-[#b9afe6]">Synthetic data. Actions are simulated.</p>}
        <button type="button" onClick={() => setTheme(dark ? 'light' : 'dark')} aria-label={themeLabel} className={`group relative mx-3 mb-1 flex h-11 items-center gap-3 rounded-full text-sm text-[#cfc6f5] transition-colors hover:bg-white/12 hover:text-white max-lg:mb-4 ${narrow ? 'justify-center' : 'px-4'}`}>
          {dark ? <Sun size={18} className="shrink-0" /> : <Moon size={18} className="shrink-0" />}
          {narrow ? <Tip>{themeLabel}</Tip> : themeLabel}
        </button>
        <button type="button" onClick={() => setCollapsed(!collapsed)} className={`mx-3 mb-4 hidden h-11 items-center gap-3 rounded-full text-sm text-[#cfc6f5] transition-colors hover:bg-white/12 hover:text-white lg:flex ${narrow ? 'justify-center' : 'px-4'}`} aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}>
          {collapsed ? <ChevronsRight size={18} /> : <><ChevronsLeft size={18} />Collapse</>}
        </button>
      </aside>
    </>
  )
}

function useClickAway(onAway) {
  const ref = useRef(null)
  useEffect(() => {
    const handler = (e) => ref.current && !ref.current.contains(e.target) && onAway()
    const key = (e) => e.key === 'Escape' && onAway()
    document.addEventListener('mousedown', handler)
    document.addEventListener('keydown', key)
    return () => { document.removeEventListener('mousedown', handler); document.removeEventListener('keydown', key) }
  })
  return ref
}

/** The same problem keeps its name when only its figures change, so 96% to 97% full is not a new case. */
const caseName = (a) => a.title.replace(/^\d+ |[\d.]+%|of \d+ /g, '')

/** The bell. It blinks red until every urgent case is fixed. */
function Notifications() {
  const { scope, user } = useApp()
  const [open, setOpen] = useState(false)
  const ref = useClickAway(() => setOpen(false))
  const { data } = useApi('/api/dashboard/overview', scope)
  const alerts = (data?.alerts ?? []).filter((a) => canOpen(user, a.link))      // only what this role works with
  const [notice, setNotice] = useState(false)
  const known = useRef([])
  const urgent = alerts.filter((a) => a.severity === 'critical')
  const names = urgent.map(caseName).join('|')
  const loaded = Boolean(data)
  const blink = urgent.length > 0
  const cases = `${urgent.length} urgent case${urgent.length === 1 ? '' : 's'}`
  // Announce new urgent cases for a few seconds. A case that is fixed is not announced.
  useEffect(() => {
    if (!loaded) return
    const now = names ? names.split('|') : []
    const added = now.some((n) => !known.current.includes(n))
    known.current = now
    if (added) setNotice(true)
  }, [names, loaded])
  useEffect(() => {
    if (!notice) return undefined
    const timer = setTimeout(() => setNotice(false), 12000)
    return () => clearTimeout(timer)
  }, [notice])
  const toggle = () => { setNotice(false); setOpen(!open) }
  return (
    <div className="relative" ref={ref}>
      <button type="button" aria-label={`Notifications, ${alerts.length} alerts, ${urgent.length} urgent`} aria-expanded={open} onClick={toggle} className={`relative flex h-10 w-10 items-center justify-center rounded-full transition-colors ${blink ? 'bell-urgent text-white' : 'text-muted hover:bg-slate-100 hover:text-ink'}`}>
        <Bell size={18} className={blink ? 'bell-ring' : ''} />{alerts.length > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-red-600 px-1 text-[11px] font-semibold text-white ring-2 ring-surface">{alerts.length}</span>}
      </button>
      {notice && blink && !open && (
        <div role="status" className="toast-in absolute right-0 top-[52px] z-40 flex w-64 items-start gap-1 rounded-2xl bg-red-600 p-1.5 text-white shadow-xl">
          <span aria-hidden="true" className="absolute -top-1.5 right-3.5 h-3 w-3 rotate-45 bg-red-600" />
          <button type="button" onClick={toggle} className="flex flex-1 items-start gap-2.5 rounded-xl p-2 text-left hover:bg-white/10">
            <AlertTriangle size={17} className="mt-0.5 shrink-0" />
            <span className="text-[13px] leading-5"><span className="block font-semibold">{cases} need{urgent.length === 1 ? 's' : ''} attention</span>Click to see them</span>
          </button>
          <button type="button" onClick={() => setNotice(false)} aria-label="Dismiss" className="rounded-full p-1.5 hover:bg-white/15"><X size={14} /></button>
        </div>
      )}
      {open && (
        <div className="absolute right-0 top-11 z-40 max-h-[70vh] w-[min(420px,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-line bg-surface shadow-xl">
          <p className="flex items-center justify-between border-b border-line px-4 py-3 text-sm font-semibold">Alerts{urgent.length > 0 && <span className="rounded-full bg-red-600 px-2.5 py-0.5 text-xs text-white">{cases}</span>}</p>
          {alerts.length ? alerts.map((a) => (
            <div key={a.title} className="flex items-center gap-3 border-b border-line/70 px-4 py-2.5 transition-colors last:border-0 hover:bg-slate-50">
              <Link to={a.link} onClick={() => setOpen(false)} className="flex min-w-0 flex-1 gap-2.5">
              {a.severity === 'critical' ? <XCircle size={16} className="mt-0.5 shrink-0 text-red-700" /> : <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-600" />}
              <span className="text-[13px]"><span className="font-medium">{a.title}</span><span className="block text-muted">{a.detail}</span></span>
              </Link>
              <FixAlert alert={a} onGo={() => setOpen(false)} />
            </div>
          )) : <p className="px-4 py-6 text-center text-sm text-muted">No active alerts.</p>}
        </div>
      )}
    </div>
  )
}

function Profile() {
  const { user, health } = useApp()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const ref = useClickAway(() => setOpen(false))
  return (
    <div className="relative" ref={ref}>
      <button type="button" aria-expanded={open} aria-label={`Profile: ${user.role}`} onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-full p-1 pr-1 transition-colors hover:bg-slate-100 xl:pr-3">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-solid text-xs font-semibold text-on-solid">{user.role.split(' ').map((w) => w[0]).slice(0, 2).join('')}</span>
        <span className="hidden text-left leading-tight xl:block"><span className="block text-[13px] font-medium">{user.role}</span></span>
      </button>
      {open && (
        <div className="absolute right-0 top-12 z-40 w-80 rounded-xl bg-slate-50 p-3 shadow-2xl ring-1 ring-line">
          <div className="indigo flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium text-white">
            <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-lime-brand text-navy-950">{user.canDecide ? <ShieldCheck size={17} /> : <Eye size={17} />}</span>
            <span className="flex-1">{user.role}<span className="block text-xs font-normal text-[#cfc6f5]">{user.canDecide ? 'Can approve actions' : 'View only'}</span></span>
          </div>
          <p className="px-2 pb-3 pt-3 text-[13px] leading-5 text-muted">Your pages: {user.pages.map((p) => PAGE_NAMES[p]).join(', ')}.</p>
          <Button icon={LogOut} className="w-full" onClick={() => navigate('/login', { state: { signOut: true } })}>Sign out or change role</Button>
          <p className="mt-3 border-t border-line px-2 pt-2 text-xs leading-5 text-muted">AI model: {health?.llm.configured ? health.llm.model : 'not configured, using built-in rules'}<br />LangSmith tracing: {health?.tracing.enabled ? `on, project ${health.tracing.project}` : 'off'}</p>
        </div>
      )}
    </div>
  )
}

/** Connection state and data time. Everything else about the data is in the menu it opens. */
function useConnection() {
  const { connection, interval } = useApp()
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const age = connection.at ? Math.max(0, Math.round((now - connection.at) / 1000)) : null
  const stale = age != null && interval > 0 && age > interval * 2 + 5
  const [label, dot] = connection.online === false ? ['Backend offline', 'bg-red-600'] : connection.online == null ? ['Connecting', 'bg-slate-400'] : stale ? ['Data is old', 'bg-amber-500'] : ['Live', 'bg-emerald-500']
  return { label, dot, refreshed: age == null ? 'Not refreshed yet' : age < 3 ? 'Refreshed just now' : age < 120 ? `Refreshed ${age}s ago` : `Refreshed ${Math.round(age / 60)} min ago` }
}

function DataMenu() {
  const { health, refresh, toast, user, interval, setRefreshInterval } = useApp()
  const [open, setOpen] = useState(false)
  const ref = useClickAway(() => setOpen(false))
  const { label, dot, refreshed } = useConnection()
  const [busy, setBusy] = useState(null)
  const [auto, setAuto] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const sim = health?.simulation
  const run = async (kind, hours) => {
    setBusy(kind)
    try {
      await post(`/api/simulation/${kind === 'reset' ? 'reset' : 'advance'}`, { hours: hours ?? 1, actor: user.name })
      if (kind === 'reset') toast('The original dataset is back. Investigation history was kept.')
      else if (kind !== 'auto') toast(`Simulation moved forward ${hours} hour${hours > 1 ? 's' : ''}.`)
      refresh()
    } catch (e) { toast(readError(e), 'error'); setAuto(false) } finally { setBusy(null) }
  }
  const latest = useRef(run)
  latest.current = run
  useEffect(() => { if (!auto) return undefined; const t = setInterval(() => latest.current('auto', 1), 12000); return () => clearInterval(t) }, [auto])
  return (
    <div className="relative" ref={ref}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-10 items-center gap-2 rounded-full px-3 text-[13px] text-muted transition-colors hover:bg-slate-100 hover:text-ink">
        <span className={`h-2 w-2 shrink-0 rounded-full ${dot}`} /><span className="font-medium">{label}</span>
        {sim?.data_clock && <span className="hidden md:inline">{fmtFull(sim.data_clock)}{sim.active && ' (simulated)'}</span>}<ChevronDown size={14} />
      </button>
      {open && (
        <div className="absolute right-0 top-11 z-40 w-72 rounded-xl border border-line bg-surface p-4 text-[13px] shadow-xl">
          <p className="font-semibold">Hospital data</p>
          <p className="mt-0.5 text-muted">Synthetic data, as of {fmtFull(sim?.data_clock)}. {refreshed}.</p>
          <div className="mt-3 flex items-end gap-2"><Select label="Refresh" value={interval} onChange={(e) => setRefreshInterval(Number(e.target.value))} options={[[15, 'Every 15 seconds'], [30, 'Every 30 seconds'], [60, 'Every minute'], [0, 'Only when I ask']]} /><Button icon={RefreshCw} aria-label="Refresh now" onClick={refresh} /></div>
          {sim?.loaded && <div className="mt-4 border-t border-line pt-3">
            <p className="font-semibold">Move time forward</p>
            <p className="mt-0.5 text-muted">{sim.active ? `Now ${sim.ticks} hours past the original data.` : 'Simulates new patients, beds and shifts.'}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" icon={FastForward} busy={busy === 'step'} disabled={auto} onClick={() => run('step', 1)}>1 hour</Button>
              <Button size="sm" icon={FastForward} busy={busy === 'jump'} disabled={auto} onClick={() => run('jump', 6)}>6 hours</Button>
              {sim.active && <Button size="sm" variant="ghost" icon={RotateCcw} busy={busy === 'reset'} onClick={() => setConfirm(true)}>Reset</Button>}
            </div>
            <label className="mt-2.5 flex w-fit cursor-pointer items-center gap-2"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} className="accent-teal-brand" />Run automatically</label>
          </div>}
        </div>
      )}
      {confirm && (
        <Modal title="Reset the simulation?" onClose={() => setConfirm(false)} footer={<><Button onClick={() => setConfirm(false)}>Cancel</Button><Button variant="dark" onClick={() => { setConfirm(false); setAuto(false); run('reset') }}>Reset simulation</Button></>}>
          <p className="text-sm leading-6 text-slate-700">Beds, patients and rosters go back to the original dataset. This also undoes simulated actions from approved recommendations. Investigations, approvals and the audit log are kept.</p>
        </Modal>
      )}
    </div>
  )
}

function Toasts() {
  const { toasts, dismiss } = useApp()
  return (
    <div aria-live="polite" className="no-print pointer-events-none fixed left-1/2 top-5 z-[60] flex w-[min(440px,calc(100vw-2rem))] -translate-x-1/2 flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} className="toast-in pointer-events-auto flex items-start gap-2.5 rounded-lg indigo px-4 py-3 text-sm text-white shadow-xl">
          {t.tone === 'error' ? <XCircle size={17} className="mt-0.5 shrink-0 text-red-300" /> : <CheckCircle2 size={17} className="mt-0.5 shrink-0 text-emerald-300" />}
          <span className="flex-1">{t.message}</span>
          <button type="button" aria-label="Dismiss" onClick={() => dismiss(t.id)}><X size={15} /></button>
        </div>
      ))}
    </div>
  )
}

function NoAccess({ page }) {
  const { user } = useApp()
  return (
    <div className="panel mx-auto mt-[12vh] max-w-md rounded-2xl bg-surface p-8 text-center">
      <span aria-hidden="true" className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-teal-50 text-teal-brand"><Lock size={24} /></span>
      <h1 className="mt-4 text-xl font-semibold tracking-tight">The {page} page is not part of your role</h1>
      <p className="mt-2 text-sm leading-6 text-muted">You are signed in as {user.role}. Sign in with another role to open this page.</p>
      <Link to={user.home} className="mt-5 inline-flex rounded-full bg-solid px-5 py-2.5 text-sm font-semibold text-on-solid">Go to my dashboard</Link>
    </div>
  )
}

export default function AppLayout() {
  const { hospitals, scope, setScope, health, user } = useApp()
  const [collapsed, setCollapsed] = useState(true)
  const [mobileOpen, setMobileOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  const units = hospitals.filter((h) => !scope.hospital_id || h.hospital_id === scope.hospital_id).flatMap((h) => h.units.map((u) => [u.unit_id, `${u.unit_name} (${h.hospital_id})`]))
  return (
    <div className="min-h-screen lg:p-3">
    <div className="shell flex min-h-screen lg:min-h-[calc(100vh-1.5rem)] lg:rounded-[2.4rem]">
      <Sidebar collapsed={collapsed} setCollapsed={setCollapsed} mobileOpen={mobileOpen} close={() => setMobileOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 px-3 pt-3 lg:px-6 lg:pt-6">
          <div className="flex min-h-14 flex-wrap items-center gap-x-2 rounded-[28px] bg-surface/95 px-2.5 sm:flex-nowrap shadow-[0_12px_30px_-20px_rgba(58,42,140,0.6)] backdrop-blur-md sm:gap-3">
            <Button variant="ghost" size="sm" icon={Menu} className="lg:hidden" aria-label="Open menu" onClick={() => setMobileOpen(true)} />
            {['/agents', '/overview'].includes(pathname) && <div className="order-last grid w-full auto-cols-fr grid-flow-col gap-2 pb-2.5 sm:order-none sm:flex sm:w-auto sm:gap-3 sm:pb-0">
              <Select label="Hospital" hideLabel value={scope.hospital_id} onChange={(e) => setScope({ hospital_id: e.target.value, unit_id: '' })} options={[['', 'All hospitals'], ...hospitals.map((h) => [h.hospital_id, h.hospital_name])]} className="w-full sm:w-52" />
              {pathname === '/overview' && <Select label="Unit" hideLabel value={scope.unit_id} onChange={(e) => setScope({ ...scope, unit_id: e.target.value })} options={[['', 'All units'], ...units]} className="w-full sm:w-48" />}
            </div>}
            <div className="ml-auto flex shrink-0 items-center gap-0 sm:gap-2"><DataMenu /><Notifications /><Profile /></div>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1560px] flex-1 p-4 pb-32 lg:p-6 lg:pb-32">
          {health && !health.database.loaded && <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">{health.database.message}</div>}
          {canOpen(user, pathname) ? <ErrorBoundary key={pathname}><Outlet /></ErrorBoundary> : <NoAccess page={PAGE_NAMES[pathname]} />}
        </main>
        {collapsed && <p className="hidden px-6 pb-5 text-xs text-muted lg:block">Synthetic data. Actions are simulated.</p>}
      </div>
      <Toasts />
      <AgentCompanion />
    </div>
    </div>
  )
}
