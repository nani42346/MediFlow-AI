import { useState } from 'react'
import { useApp } from '../hooks/AppContext'
import { Empty } from './ui'

/** Each state has its own colour and its own mark, so colour is never the only clue. */
const STATES = {
  available: { label: 'Available', color: '#1b9e57', mark: '✓' },
  occupied: { label: 'Occupied', color: '#d13b40' },
  cleaning: { label: 'Cleaning', color: '#f2b233', mark: '~', dark: true },
  reserved: { label: 'Reserved', color: '#2f7fe0', mark: 'R' },
  isolation: { label: 'Isolation hold', color: '#7d4fc2', mark: '!' },
  maintenance: { label: 'Under repair', color: '#64748b', mark: '×' },
  check: { label: 'Check record', color: '#ffffff', mark: '?', dark: true, border: '#b45309' },
}
function stateOf(bed) {
  if (bed.status === 'Occupied') return 'occupied'
  if (bed.readiness === 'Ready') return 'available'
  return { Cleaning: 'cleaning', Reserved: 'reserved', 'Isolation Hold': 'isolation', Maintenance: 'maintenance' }[bed.status] ?? 'check'
}

/** A bed seen from above: headboard, pillow and blanket. An occupied bed has a person in it. */
function BedShape({ state, className }) {
  const s = STATES[state]
  const edge = s.border ?? s.color
  return (
    <svg viewBox="0 0 40 58" className={className} aria-hidden="true">
      <rect x="2" y="1" width="36" height="5" rx="2.5" fill={edge} />
      <rect x="4" y="5" width="32" height="51" rx="5" fill="#fff" stroke={edge} strokeWidth="2" />
      <rect x="10" y="9" width="20" height="10" rx="4" fill={edge} opacity="0.25" />
      <path d="M5 25 Q20 20 35 25 V51 a4 4 0 0 1 -4 4 H9 a4 4 0 0 1 -4 -4 Z" fill={s.color} stroke={edge} strokeWidth={s.border ? 1.5 : 0} />
      {state === 'occupied' ? <><circle cx="20" cy="15" r="5.5" fill="#5b3a2e" /><path d="M11 34 Q20 23 29 34 V46 H11 Z" fill="#fff" opacity="0.28" /></>
        : <text x="20" y="46" textAnchor="middle" fontSize="17" fontWeight="700" fill={s.dark ? '#17113d' : '#fff'}>{s.mark}</text>}
    </svg>
  )
}

/** Every bed in the chosen hospital or ward, like a seat plan. Click a bed for its details. */
export default function BedMap({ beds, onOpen }) {
  const { hospitals } = useApp()
  const [only, setOnly] = useState(null)       // the state picked in the colour key
  if (!beds.length) return <Empty>No beds were found here.</Empty>
  const count = (list, state) => list.filter((b) => stateOf(b) === state).length
  const wards = Object.values(beds.reduce((all, b) => { (all[b.unit_id] ??= []).push(b); return all }, {}))
  const groups = hospitals.map((h) => [h, wards.filter((w) => w[0].hospital_id === h.hospital_id)]).filter(([, w]) => w.length)
  return (
    <div className="space-y-6">
      <div role="group" aria-label="Colour key" className="flex flex-wrap gap-2">
        {Object.entries(STATES).filter(([k]) => k === 'available' || k === 'occupied' || count(beds, k)).map(([k, s]) => (
          <button key={k} type="button" aria-pressed={only === k} onClick={() => setOnly(only === k ? null : k)} className={`flex items-center lift gap-2 rounded-full bg-surface py-1.5 pl-3 pr-4 text-[13px] ring-1 ${only === k ? 'ring-2 ring-solid' : 'ring-line'}`}>
            <BedShape state={k} className="h-7 w-5" />{s.label}<b className="font-semibold tabular-nums">{count(beds, k)}</b>
          </button>
        ))}
        {only && <button type="button" onClick={() => setOnly(null)} className="px-2 text-[13px] font-medium text-teal-brand hover:underline">Show all beds</button>}
      </div>
      {groups.map(([h, list]) => (
        <section key={h.hospital_id}>
          {groups.length > 1 && <h2 className="mb-3 text-base font-semibold">{h.hospital_name}</h2>}
          <div className={`grid items-start gap-4 ${list.length > 1 ? 'xl:grid-cols-2' : ''}`}>
            {list.map((ward) => (
              <article key={ward[0].unit_id} className="panel rounded-xl bg-surface p-4 sm:p-5">
                <header className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <h3 className="text-lg font-semibold tracking-tight">{ward[0].unit_name}</h3>
                  <p className="text-[13px] text-muted">{ward.length} beds, {count(ward, 'occupied')} occupied, <span className="font-semibold text-ink">{count(ward, 'available')} available</span></p>
                </header>
                <div className="grid grid-cols-[repeat(auto-fill,minmax(46px,1fr))] gap-x-2 gap-y-3">
                  {ward.map((b) => {
                    const state = stateOf(b)
                    const text = `Bed ${b.bed_id}: ${STATES[state].label}`
                    return (
                      <button key={b.bed_id} type="button" title={text} aria-label={text} onClick={() => onOpen(b.bed_id)} className={`flex flex-col items-center gap-1 rounded-lg py-1 transition duration-200 hover:-translate-y-1 hover:scale-110 hover:bg-slate-100 ${only && only !== state ? 'opacity-15' : ''}`}>
                        <BedShape state={state} className="h-[52px] w-9" /><span className="text-[11px] font-medium leading-none tabular-nums text-slate-700">{b.bed_id.split('-').pop()}</span>
                      </button>
                    )
                  })}
                </div>
              </article>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
