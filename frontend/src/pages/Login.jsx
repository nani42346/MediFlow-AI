import { ArrowLeft, ArrowRight, Check, ChevronDown, Eye, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useApp } from '../hooks/AppContext'
import { useHospital } from '../hooks/useHospital'
import { canOpen, PAGE_NAMES, ROLES } from '../services/roles'
import './landing.css'

export default function Login() {
  const { user, signIn, signOut, theme } = useApp()
  const navigate = useNavigate()
  const { state } = useLocation()
  const from = state?.from
  const leaving = Boolean(state?.signOut)                       // came here from "Sign out": the next role starts on its own dashboard
  const [id, setId] = useState('')
  const [missing, setMissing] = useState(false)
  const [wide] = useState(() => window.innerWidth >= 1024)      // phones get the form only
  const { holder } = useHospital(wide)
  const role = ROLES.find((r) => r.id === id)

  useEffect(() => {
    if (!leaving) return
    signOut()
    navigate('/login', { replace: true, state: null })
  }, [leaving]) // eslint-disable-line react-hooks/exhaustive-deps

  if (user && !leaving) return <Navigate to={from && canOpen(user, from.pathname) ? from : user.home} state={from?.state} replace />

  const submit = (e) => {
    e.preventDefault()
    if (!role) { setMissing(true); return }
    signIn(role.id)
    // Go back to the page that asked for sign-in, if this role may see it. Otherwise open the role's own dashboard.
    if (from && canOpen(role, from.pathname)) navigate(`${from.pathname}${from.search}`, { replace: true, state: from.state })
    else navigate(role.home, { replace: true })
  }

  return (
    <div className="landing min-h-screen" data-tone={theme === 'dark' ? 'night' : 'blue'}>
      <div aria-hidden="true" className="sky" />
      <div aria-hidden="true" className="stage"><div ref={holder} className="absolute inset-0" /></div>
      <main className="relative z-10 flex min-h-screen items-center px-5 py-10 sm:px-10 lg:px-[6vw]">
        <form onSubmit={submit} noValidate className="w-full max-w-[420px] rounded-[2rem] bg-white p-7 text-[#0f2747] shadow-[0_40px_80px_-30px_rgba(8,24,54,.7)] max-lg:mx-auto sm:p-9">
          <Link to="/" className="flex w-fit items-center gap-1.5 text-[13px] font-medium text-[#4b6180] hover:text-[#0f2747]"><ArrowLeft size={15} />Back to the hospital</Link>
          <p className="mt-6 flex items-center gap-3"><img src="/favicon.svg" alt="" className="h-10 w-10 rounded-full" /><span className="leading-tight"><b className="block text-lg font-semibold tracking-tight">MediFlow AI</b><span className="block text-xs leading-4 text-[#4b6180]">Multi-Agent Hospital Capacity and Patient Flow Planner</span></span></p>
          <h1 className="mt-6 text-4xl font-semibold tracking-[-0.035em]">Sign in</h1>
          <p className="mt-2 text-[15px] leading-6 text-[#4b6180]">Choose your role to open your dashboard.</p>

          <label htmlFor="role" className="mt-7 block text-sm font-semibold">Role</label>
          <div className="relative mt-2">
            <select id="role" value={id} aria-invalid={missing} aria-describedby={missing ? 'role-error' : undefined} onChange={(e) => { setId(e.target.value); setMissing(false) }} className={`login-select h-14 w-full appearance-none rounded-2xl border-2 bg-white pl-4 pr-12 text-base font-medium outline-none transition-colors focus:border-[#0f7f76] ${missing ? 'border-[#c2362f]' : 'border-[#cfdbe8] hover:border-[#9fb6cf]'}`}>
              <option value="" disabled>Select your role</option>
              {ROLES.map((r) => <option key={r.id} value={r.id}>{r.role}</option>)}
            </select>
            <ChevronDown size={20} aria-hidden="true" className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-[#4b6180]" />
          </div>
          {missing && <p id="role-error" role="alert" className="mt-2 text-sm font-medium text-[#c2362f]">Select a role first.</p>}

          {role && (
            <div key={role.id} aria-live="polite" className="step mt-4 rounded-2xl bg-[#edf5f4] p-4 text-sm">
              <p className="leading-6">{role.about}</p>
              <ul className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5">{role.pages.map((p) => <li key={p} className="flex items-center gap-1.5"><Check size={15} className="shrink-0 text-[#0f7f76]" />{PAGE_NAMES[p]}</li>)}</ul>
              <p className="mt-3 flex items-center gap-1.5 border-t border-[#cfe3e0] pt-3 font-semibold">{role.canDecide ? <ShieldCheck size={16} className="text-[#0f7f76]" /> : <Eye size={16} className="text-[#4b6180]" />}{role.canDecide ? 'Can approve actions' : 'View only'}</p>
            </div>
          )}

          <button type="submit" className="mt-6 flex h-14 w-full items-center justify-center gap-2.5 rounded-full bg-[#0f7f76] text-base font-semibold text-white transition duration-200 hover:-translate-y-0.5 hover:bg-[#0b665f]">Sign in<ArrowRight size={18} /></button>
        </form>
      </main>
    </div>
  )
}
