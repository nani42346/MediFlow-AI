import { ArrowDown, ArrowRight, ArrowUpRight, Check, Menu, Moon, Sun, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApp } from '../hooks/AppContext'
import { useApi } from '../hooks/useApi'
import { useHospital } from '../hooks/useHospital'
import { SPOTS } from '../services/spots'
import './landing.css'

const HOSPITAL = 'H01'
const STATE_NAMES = { occupied: 'Occupied', blocked: 'Empty but blocked', ready: 'Ready for a patient' }
const stateOf = (b) => (b.status === 'Occupied' ? 'occupied' : b.readiness === 'Ready' ? 'ready' : 'blocked')

const MENU = [['#top', 'Intro'], ['#about', 'What it does'], ['#pages', 'Pages'], ['#hospital', 'The hospital'], ['#start', 'Start']]
const STEPS = [
  [0, 'Floor and walls', 'Six patient rooms around one nurse station.'],
  [0.4, 'Rooms and equipment', 'Beds, curtains, monitors and the nurse station move in.'],
  [0.74, 'Patients and staff', 'Two beds stay empty. One still needs cleaning, so only one is ready.'],
  [0.9, 'Ready to plan', 'The agents watch beds like these in every ward.'],
]
const clamp = (v) => Math.min(1, Math.max(0, v))

// ---------- small pictures for the page cards, drawn from live data where there is any
function BedDots({ beds }) {
  return <div className="grid grid-cols-[repeat(20,1fr)] gap-[3px] sm:gap-1.5">{beds.map((b) => <i key={b.id} className={`aspect-[2/3] rounded-[3px] ${{ occupied: 'bg-white/30', blocked: 'bg-[#f5a04c]', ready: 'bg-white' }[b.state]}`} />)}</div>
}
function Ring({ value }) {
  return (
    <svg viewBox="0 0 120 120" className="mx-auto h-full max-h-56" aria-hidden="true">
      <circle cx="60" cy="60" r="46" fill="none" stroke="#0f2747" strokeOpacity=".12" strokeWidth="13" />
      <circle cx="60" cy="60" r="46" fill="none" stroke="#0f2747" strokeWidth="13" strokeLinecap="round" pathLength="100" strokeDasharray={`${value ?? 0} 100`} transform="rotate(-90 60 60)" />
      <text x="60" y="68" textAnchor="middle" fontSize="23" fontWeight="600" fill="#0f2747">{value == null ? '' : `${value}%`}</text>
    </svg>
  )
}
const Steps = () => (
  <div className="mx-auto w-full max-w-sm space-y-2.5 text-sm text-white">
    <p className="ml-auto w-fit rounded-2xl rounded-br-md bg-white px-4 py-2.5 font-medium text-[#0f2747]">Will beds be available tomorrow?</p>
    {['Make the plan', 'Check beds and discharges', 'Suggest actions'].map((t) => <p key={t} className="flex w-fit items-center gap-2.5 rounded-2xl bg-white/12 px-4 py-2.5"><Check size={15} />{t}</p>)}
  </div>
)
const Shifts = () => (
  <div className="w-full space-y-3">{[['Morning', 0, 38], ['Evening', 31, 38], ['Night', 62, 38]].map(([t, x, w]) => <div key={t} className="h-10 rounded-full bg-[#0f2747]/8"><p className="flex h-full items-center rounded-full bg-[#0f2747] px-4 text-sm font-medium text-white" style={{ marginLeft: `${x}%`, width: `${w}%` }}>{t}</p></div>)}</div>
)
const Policy = () => (
  <div className="mx-auto w-56 rounded-2xl bg-white p-5 shadow-xl"><p className="mb-4 flex w-fit items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-[#065f46]"><Check size={13} />Approved</p>{[90, 100, 74, 96, 60].map((w) => <i key={w} className="mb-2.5 block h-2 rounded-full bg-[#0f2747]/14" style={{ width: `${w}%` }} />)}</div>
)
const Decide = () => (
  <div className="flex flex-wrap justify-center gap-2.5 text-sm font-semibold"><span className="flex items-center gap-1.5 rounded-full bg-[#d5f35b] px-5 py-3 text-[#0f2747]"><Check size={16} />Approve</span><span className="rounded-full bg-white/14 px-5 py-3 text-white">Revise</span><span className="rounded-full bg-white/14 px-5 py-3 text-white">Reject</span></div>
)

/** Adds `in` when the element comes into view. */
function Reveal({ as: Tag = 'div', className = '', ...props }) {
  const ref = useRef(null)
  useEffect(() => {
    const watcher = new IntersectionObserver(([e]) => { if (e.isIntersecting) { ref.current?.classList.add('in'); watcher.disconnect() } }, { threshold: 0.15 })
    watcher.observe(ref.current)
    return () => watcher.disconnect()
  }, [])
  return <Tag ref={ref} className={`reveal ${className}`} {...props} />
}

export default function Landing() {
  const { theme, setTheme, user } = useApp()
  const { data, error } = useApi('/api/beds', { hospital_id: HOSPITAL })
  const hero = useRef(null)
  const build = useRef(null)
  const finish = useRef(null)
  const labels = useRef(new Map())
  const [tone, setTone] = useState('blue')
  const [step, setStep] = useState(0)
  const [menu, setMenu] = useState(false)
  const [loaded, setLoaded] = useState(false)      // the loading screen is gone
  const { holder, engine } = useHospital(loaded, labels)
  const [percent, setPercent] = useState(0)
  const [giveUp, setGiveUp] = useState(false)

  const beds = useMemo(() => (data?.beds ?? []).map((b) => ({ id: b.bed_id, unit: b.unit_id, name: b.unit_name, state: stateOf(b) })), [data])
  const wards = useMemo(() => Object.values(beds.reduce((all, b) => {
    const w = (all[b.unit] ??= { id: b.unit, name: b.name, total: 0, occupied: 0, ready: 0 })
    w.total += 1
    if (b.state !== 'blocked') w[b.state] += 1
    return all
  }, {})), [beds])
  const count = (state) => beds.filter((b) => b.state === state).length
  const settled = Boolean(data || error || giveUp)

  useEffect(() => { const t = setTimeout(() => setGiveUp(true), 4000); return () => clearTimeout(t) }, [])

  // Loading counter: runs to 90 while waiting, then to 100
  useEffect(() => {
    if (loaded) return undefined
    const t = setInterval(() => setPercent((p) => Math.min(settled ? 100 : 90, p + 6)), 30)
    return () => clearInterval(t)
  }, [loaded, settled])
  useEffect(() => { if (percent === 100) setLoaded(true) }, [percent])

  // The scroll position decides how much of the hospital is standing
  useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const onScroll = () => {
      const h = window.innerHeight
      const b = build.current.getBoundingClientRect()
      const f = finish.current.getBoundingClientRect()
      const left = clamp(-hero.current.getBoundingClientRect().top / (h * 0.85))
      const progress = clamp(-b.top / (b.height - h))
      const near = b.top < h * 0.55
      setTone(near || left < 0.45 ? 'blue' : 'light')
      setStep(STEPS.findLastIndex(([at]) => progress >= at * 0.85))
      const text = left > 0.35 && b.top > h * 0.3
      holder.current.parentElement.style.opacity = text ? (reduced ? 0.08 : b.top > h * 2 && left < 1 ? 0.42 : 0.24) : 1
      if (engine.current) {
        engine.current.target.built = reduced ? 1 : near ? clamp(progress / 0.82) : 1 - left
        engine.current.target.orbit = near ? 0.02 + progress * 0.98 : 0
        engine.current.target.ring = reduced ? 0 : clamp((h * 0.7 - f.top) / (h * 0.75))
      }
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => { window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll) }
  }, [holder, engine])

  useEffect(() => {
    if (!menu) return undefined
    const key = (e) => e.key === 'Escape' && setMenu(false)
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [menu])

  const dark = theme === 'dark'
  const entry = user ? user.home : '/login'
  const enter = user ? 'My dashboard' : 'Sign in'
  const occupied = beds.length ? Math.round((1000 * count('occupied')) / beds.length) / 10 : null
  const cards = [
    ['/agents', 'Ask the agents', 'Ask one question. The agents plan it, check the hospital data and suggest what to do.', 'bg-[#0f7f76]', <Steps />],
    ['/bed-flow', 'Beds and flow', 'Every bed in every ward, by colour, and where patients wait.', 'bg-[#16335e]', <BedDots beds={beds} />],
    ['/overview', 'Overview', 'How the hospitals are doing right now, with charts and alerts.', 'bg-[#f5a04c]', <Ring value={occupied} />],
    ['/staffing', 'Staffing', 'Who is on duty, their timings, and which wards are short.', 'bg-[#c4e2db]', <Shifts />],
    ['/policies', 'Policies', 'The agents only use an approved version that is in date.', 'bg-[#d5e1ed]', <Policy />],
    ['/reports', 'Reports', 'What was asked, what the agents suggested and who decided.', 'bg-[#1d4a7d]', <Decide />],
  ]
  const open = 'inline-flex items-center gap-3 rounded-full bg-[var(--fg)] px-6 py-3.5 text-sm font-semibold text-[var(--bg)] transition-transform duration-200 hover:-translate-y-0.5'

  return (
    <div id="top" className="landing" data-tone={dark ? 'night' : tone}>
      <div aria-hidden="true" className="sky" />
      <div aria-hidden="true" className={`loader ${loaded ? 'gone' : ''}`}><span>{String(percent).padStart(3, '0')}</span></div>

      <div aria-hidden="true" className="stage">
        <div ref={holder} className="absolute inset-0" />
        {SPOTS.map((x) => <span key={x.id} ref={(el) => { if (el) labels.current.set(x.id, el); else labels.current.delete(x.id) }} className="ward-label">{x.state && <i className={`key ${x.state}`} />}{x.text}</span>)}
      </div>

      <header className="fixed inset-x-0 top-0 z-30 flex items-center gap-2 px-5 py-4 sm:px-10 sm:py-6">
        <a href="#top" className="mr-auto flex items-center gap-2.5 rounded-full bg-[var(--glass)] py-1 pl-1 pr-4 text-lg font-semibold tracking-tight transition-colors duration-700"><img src="/favicon.svg" alt="" className="h-8 w-8 rounded-full" /><span className="leading-tight">MediFlow AI<span className="block text-xs font-normal tracking-normal text-[var(--dim)] max-md:hidden">Multi-Agent Hospital Capacity and Patient Flow Planner</span></span></a>
        <button type="button" aria-label={dark ? 'Light mode' : 'Dark mode'} onClick={() => setTheme(dark ? 'light' : 'dark')} className="chip w-10 justify-center !px-0">{dark ? <Sun size={16} /> : <Moon size={16} />}</button>
        <Link to={entry} className="chip max-sm:!hidden">{enter}<ArrowUpRight size={15} /></Link>
        <button type="button" aria-expanded={menu} onClick={() => setMenu(!menu)} className="chip">{menu ? 'Close' : 'Menu'}{menu ? <X size={15} /> : <Menu size={15} />}</button>
        {menu && (
          <nav aria-label="Page sections" className="absolute right-5 top-[72px] w-64 rounded-3xl bg-white p-3 text-[#0f2747] shadow-2xl sm:right-10 sm:top-[84px]">
            {MENU.map(([to, label]) => <a key={to} href={to} onClick={() => setMenu(false)} className="flex items-center justify-between rounded-2xl px-4 py-3 text-base font-medium hover:bg-[#e6eff7]">{label}<ArrowRight size={16} /></a>)}
            <Link to={entry} className="mt-2 flex items-center justify-between rounded-2xl bg-[#0f2747] px-4 py-3 text-base font-medium text-white">{enter}<ArrowUpRight size={16} /></Link>
          </nav>
        )}
      </header>

      <main className="relative z-10">
        <section ref={hero} className={`hero relative h-[100svh] min-h-[560px] px-5 sm:px-10 ${loaded ? 'in' : ''}`}>
          <div className="absolute left-5 top-24 sm:left-10 sm:top-28 lg:top-1/2 lg:-translate-y-[54%]">
            <h1 className="text-[clamp(2.7rem,5.6vw,6rem)] font-semibold leading-[1.02] tracking-[-0.045em]">
              {['A bed', 'for every', 'patient.'].map((line, i) => <span key={line} className="line"><span style={{ animationDelay: `${0.3 + i * 0.12}s` }}>{line}</span></span>)}
            </h1>
            <p className="mt-5 max-w-80 leading-7 text-[var(--dim)] max-lg:hidden">See which beds are full, which are blocked and which are ready. Then let AI agents plan the next step.</p>
            <Link to={entry} className={`${open} mt-5 lg:mt-8`}>{enter}<ArrowRight size={17} /></Link>
          </div>
          <div className="absolute inset-x-5 bottom-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-3 text-[13px] sm:inset-x-10 sm:bottom-8">
            {beds.length > 0 && <ul className="flex flex-wrap gap-x-6 gap-y-1.5"><li className="font-semibold max-sm:w-full">Aarogya General, {beds.length} beds</li>{Object.entries(STATE_NAMES).map(([k, name]) => <li key={k} className="flex items-center gap-2"><i className={`key ${k}`} />{name}<b className="font-semibold tabular-nums">{count(k)}</b></li>)}</ul>}
            <a href="#about" className="ml-auto flex items-center gap-2 font-medium">Scroll to explore<ArrowDown size={15} /></a>
          </div>
        </section>

        <section className="flex min-h-[110svh] items-center justify-center px-5 text-center">
          <Reveal as="h2" className="rise text-[clamp(2.6rem,7vw,7rem)] font-semibold leading-[1.02] tracking-[-0.045em]">Let’s find the<br />next <em>free bed</em>.</Reveal>
        </section>

        <section id="about" className="mx-auto max-w-[1400px] scroll-mt-28 px-5 pb-32 sm:px-10">
          <Reveal as="h2" className="rise text-[clamp(2.4rem,6.4vw,6.4rem)] font-semibold leading-[1.02] tracking-[-0.045em]"><span className="md:ml-[16%]">Beyond the bed count.</span><br />Into patient flow.</Reveal>
          <div className="mt-14 grid gap-10 md:mt-20 md:grid-cols-2">
            <p className="text-[clamp(3.2rem,8vw,7rem)] font-semibold leading-none tracking-[-0.05em] tabular-nums">{beds.length ? <>{beds.length - count('occupied')}<span className="mt-3 block max-w-72 text-base font-normal leading-6 tracking-normal text-[var(--dim)]">beds are empty in this hospital, but only {count('ready')} {count('ready') === 1 ? 'is' : 'are'} ready for a patient.</span></> : null}</p>
            <div className="max-w-xl">
              <p className="text-xl font-medium leading-8 tracking-tight">An empty bed is not always a free bed. It may need cleaning or a repair, or be held for someone else.</p>
              <p className="mt-4 leading-7 text-[var(--dim)]">A team of AI agents checks beds, waiting patients, staff and policies together. They explain what is holding things up and suggest what to do. A manager approves every action.</p>
              <Link to="/agents" className={`${open} mt-8`}>Ask the agents<ArrowRight size={17} /></Link>
            </div>
          </div>
        </section>

        <section id="pages" className="mx-auto max-w-[1400px] scroll-mt-24 px-5 pb-40 sm:px-10">
          <Reveal as="h2" className="rise mb-12 text-[clamp(2.6rem,7vw,6.4rem)] font-semibold leading-[1] tracking-[-0.045em]">Six pages.<br />One hospital.</Reveal>
          <div className="grid gap-x-6 gap-y-12 md:grid-cols-2">
            {cards.map(([to, title, text, color, picture]) => (
              <Reveal key={to}>
                <Link to={to} className="group block">
                  <div className={`wipe relative flex aspect-[16/10] items-center overflow-hidden rounded-[1.75rem] p-6 sm:p-10 ${color}`}><div aria-hidden="true" className="h-full w-full content-center transition-transform duration-500 group-hover:scale-[1.04]">{picture}</div></div>
                  <div className="mt-5 flex items-start gap-4"><div className="flex-1"><h3 className="text-2xl font-semibold tracking-tight">{title}</h3><p className="mt-1.5 max-w-md text-[15px] leading-6 text-[var(--dim)]">{text}</p></div><span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#0f7f76] text-white transition-transform duration-300 group-hover:rotate-45"><ArrowUpRight size={19} /></span></div>
                </Link>
              </Reveal>
            ))}
          </div>
        </section>

        <section id="hospital" ref={build} className="h-[420svh]">
          <div className="sticky top-0 flex h-[100svh] flex-col justify-between px-5 pb-8 pt-24 sm:px-10 sm:pt-28">
            <h2 className="text-[clamp(1.7rem,3vw,2.8rem)] font-semibold leading-[1.08] tracking-[-0.035em]"><span className="text-[var(--dim)]">From empty ground</span><br />to working hospital.</h2>
            {wards.length > 0 && (
              <div className="absolute right-10 top-28 w-60 rounded-3xl bg-[var(--glass)] p-5 max-xl:hidden">
                <p className="font-semibold">Wards right now</p>
                <ul className="mt-3 space-y-3 text-[13px]">{wards.map((w) => <li key={w.id}><p className="flex justify-between gap-3"><span className="truncate">{w.name}</span><b className="font-semibold tabular-nums">{w.occupied}/{w.total}</b></p><i className="mt-1 block h-1.5 overflow-hidden rounded-full bg-white/20"><i className="block h-full rounded-full bg-[#8fd6c6]" style={{ width: `${(100 * w.occupied) / w.total}%` }} /></i></li>)}</ul>
                <p className="mt-4 text-xs text-[var(--dim)]">Occupied beds of all beds</p>
              </div>
            )}
            <div className="flex flex-wrap items-end justify-between gap-6">
              <div className="min-h-28 max-w-md rounded-3xl bg-[var(--glass)] px-5 py-4" key={step}><p className="step text-xl font-semibold tracking-tight">{STEPS[step]?.[1]}</p><p className="step mt-1.5 text-[15px] leading-6 text-[var(--dim)]">{STEPS[step]?.[2]}</p></div>
              <div className="flex gap-1.5" aria-hidden="true">{STEPS.map(([at], i) => <i key={at} className={`h-1 w-10 rounded-full transition-colors duration-500 ${i <= step ? 'bg-[var(--fg)]' : 'bg-[var(--fg)]/20'}`} />)}</div>
            </div>
          </div>
        </section>

        <section id="start" ref={finish} className="h-[150svh]">
          <div className="sticky top-0 flex h-[calc(100svh-var(--foot))] flex-col items-center justify-center px-5 pt-16 text-center">
            <h2 className="text-[clamp(2.8rem,7.4vw,7rem)] font-semibold leading-[1] tracking-[-0.045em]"><em>Let’s plan</em><br />together<em>.</em></h2>
            <p className="mt-6 max-w-sm leading-7 text-[var(--dim)]">Ask about beds, waiting patients, staff or policies.</p>
            <Link to="/agents" className={`${open} mt-8`}>Ask the agents<ArrowRight size={17} /></Link>
          </div>
        </section>
      </main>

      <footer className="relative z-10 flex flex-wrap items-center justify-between gap-x-8 gap-y-3 min-h-[var(--foot)] border-t border-[var(--fg)]/12 bg-[var(--bg)] px-5 py-5 text-sm transition-colors duration-700 sm:px-10">
        <b className="font-semibold">MediFlow AI: Multi-Agent Hospital Capacity and Patient Flow Planner</b><span className="text-[var(--dim)]">Synthetic data. Actions are simulated.</span>
        <nav aria-label="App pages" className="flex flex-wrap gap-x-5 gap-y-2">{cards.map(([to, title]) => <Link key={to} to={to} className="hover:underline">{title}</Link>)}</nav>
      </footer>
    </div>
  )
}
