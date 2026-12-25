/**
 * Demo roles for the sign-in page. `pages` are the pages a role may open, `home` is its own dashboard.
 * This only shapes the screens: there is no password. The backend checks `canDecide` roles again on every approval.
 */
export const ROLES = [
  { id: 'operations', role: 'Operations Manager', name: 'Operations Manager', canDecide: true, home: '/overview', pages: ['/agents', '/overview', '/bed-flow', '/staffing', '/policies', '/inbox', '/reports'], about: 'Sees every page and decides on suggested actions.' },
  { id: 'site', role: 'Clinical Site Manager', name: 'Clinical Site Manager', canDecide: true, home: '/bed-flow', pages: ['/agents', '/overview', '/bed-flow', '/inbox', '/reports'], about: 'Runs beds and patient flow, and decides on suggested actions.' },
  { id: 'analyst', role: 'Operations Analyst', name: 'Operations Analyst', canDecide: false, home: '/overview', pages: ['/agents', '/overview', '/bed-flow', '/staffing', '/inbox', '/reports'], about: 'Studies the figures and reports.' },
]
export const PAGE_NAMES = { '/agents': 'Ask the agents', '/overview': 'Overview', '/bed-flow': 'Beds and flow', '/staffing': 'Staffing', '/policies': 'Policies', '/inbox': 'Department inbox', '/reports': 'Reports' }
/** Can this user open this address? Addresses that are not app pages are not blocked here. */
export const canOpen = (user, path) => { const page = path.split('?')[0]; return !(page in PAGE_NAMES) || Boolean(user?.pages.includes(page)) }
