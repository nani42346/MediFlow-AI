const date = (options) => new Intl.DateTimeFormat('en-GB', options)
const dayTime = date({ day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
const full = date({ day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const dayOnly = date({ day: '2-digit', month: 'short' })
const longDay = date({ day: '2-digit', month: 'short', year: 'numeric' })
const timeOnly = date({ hour: '2-digit', minute: '2-digit' })

const format = (f) => (v) => (v ? f.format(new Date(v)) : 'Not recorded')
export const fmtDayTime = format(dayTime)
export const fmtFull = format(full)
export const fmtDay = format(dayOnly)
export const fmtLongDay = format(longDay)
export const fmtTime = format(timeOnly)
export const fmtNumber = (n) => (n == null ? 'No data' : n.toLocaleString('en-IN'))
export const fmtMoney = (n, currency = 'INR', compact = false) =>
  n == null ? 'No data' : new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: compact ? 1 : 0, notation: compact ? 'compact' : 'standard' }).format(n)
export const fmtMonth = (m) => date({ month: 'short', year: '2-digit' }).format(new Date(`${m}-01T00:00`))

export const AGENTS = {
  supervisor: 'Supervisor',
  bed_flow_agent: 'Bed and Flow Agent',
  staffing_agent: 'Staffing and Cost Agent',
  policy_agent: 'Policy and Scheduling Agent',
  validation_engine: 'Validation Engine',
}
export const INTENTS = {
  ed_flow: 'Emergency flow and boarding', bed_capacity: 'Bed capacity and readiness', discharge_delay: 'Discharge delays', staffing: 'Staffing and skills',
  cost: 'Staffing cost and budget', surge: 'Surge planning', forecast: 'Bed availability forecast', scheduling: 'Theatre scheduling', policy: 'Policy and compliance', overview: 'Hospital overview', out_of_scope: 'Outside this tool’s scope',
}
export const toolName = (t) => { const s = t.replace(/_tool$/, '').replaceAll('_', ' '); return s[0].toUpperCase() + s.slice(1) }
export const sentence = (s) => { const t = s.replaceAll('_', ' '); return t[0].toUpperCase() + t.slice(1) }

/** What each agent does, in one line. */
export const AGENT_JOBS = {
  supervisor: 'Understands the question, makes the plan and picks the agents',
  bed_flow_agent: 'Checks beds, emergency waits and late discharges',
  staffing_agent: 'Checks nurses, qualifications, cover and cost',
  policy_agent: 'Finds the approved policy and checks theatre lists',
  validation_engine: 'Checks the evidence with fixed rules, without AI',
}
/** What each tool checks, in plain words. */
const CHECKS = {
  bed_lookup_tool: 'Status of every bed', occupancy_analysis_tool: 'How full each unit is', bed_readiness_tool: 'Which vacant beds are really ready', equipment_status_tool: 'Equipment faults',
  discharge_delay_tool: 'Late discharges and why', ed_boarding_analysis_tool: 'Emergency patients waiting for a bed', patient_movement_tool: 'Recent admissions and discharges', surge_projection_tool: 'Beds needed and beds available',
  staff_roster_skill_tool: 'Qualified nurses for the shift', staffing_cost_estimator_tool: 'Cost of extra cover', policy_search_tool: 'Approved policy rules', theatre_schedule_tool: 'Overlapping operations',
}
export const checkName = (t) => CHECKS[t] ?? toolName(t)
