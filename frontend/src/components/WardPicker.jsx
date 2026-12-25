import { useApp } from '../hooks/AppContext'

function Choice({ active, onClick, children }) {
  return <button type="button" aria-pressed={active} onClick={onClick} className={`lift rounded-full px-4 py-2 text-[13px] font-medium ring-1 ${active ? 'bg-solid text-on-solid ring-solid' : 'bg-surface text-slate-700 ring-line'}`}>{children}</button>
}

/** Choose a hospital, then a ward in it. The choice applies to the whole page. */
export default function WardPicker() {
  const { hospitals, scope, setScope } = useApp()
  const hospital = hospitals.find((h) => h.hospital_id === scope.hospital_id)
  return (
    <div className="mb-5 space-y-2.5">
      <div role="group" aria-label="Hospital" className="flex flex-wrap gap-2">
        <Choice active={!hospital} onClick={() => setScope({ hospital_id: '', unit_id: '' })}>All hospitals</Choice>
        {hospitals.map((h) => <Choice key={h.hospital_id} active={h === hospital} onClick={() => setScope({ hospital_id: h.hospital_id, unit_id: '' })}>{h.hospital_name}</Choice>)}
      </div>
      {hospital && (
        <div role="group" aria-label="Ward" className="flex flex-wrap gap-2">
          <Choice active={!scope.unit_id} onClick={() => setScope({ ...scope, unit_id: '' })}>All wards</Choice>
          {hospital.units.map((u) => <Choice key={u.unit_id} active={u.unit_id === scope.unit_id} onClick={() => setScope({ ...scope, unit_id: u.unit_id })}>{u.unit_name}</Choice>)}
        </div>
      )}
    </div>
  )
}
