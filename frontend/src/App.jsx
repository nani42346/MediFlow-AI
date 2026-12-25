import { lazy, Suspense } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import { Empty } from './components/ui'
import { useApp } from './hooks/AppContext'
import AppLayout from './layouts/AppLayout'
import Login from './pages/Login'
import BedFlow from './pages/BedFlow'
import Inbox from './pages/Inbox'
import Investigation from './pages/Investigation'
import Overview from './pages/Overview'
import Policies from './pages/Policies'
import Reports from './pages/Reports'
import Staffing from './pages/Staffing'

const Landing = lazy(() => import('./pages/Landing'))      // loads the 3D code only on the landing page

/** Old /investigation links open the agents page. */
function ToAgents() {
  const { search, state } = useLocation()
  return <Navigate to={`/agents${search}`} state={state} replace />
}

/** The landing page. Saved links such as /?id=INV-1 still open that investigation. */
function Start() {
  const { search } = useLocation()
  if (new URLSearchParams(search).has('id')) return <ToAgents />
  return <ErrorBoundary><Suspense fallback={null}><Landing /></Suspense></ErrorBoundary>
}

/** The app pages need a signed-in role. After sign-in the visitor returns to the page they wanted. */
function SignedIn({ children }) {
  const { user } = useApp()
  const from = useLocation()
  return user ? children : <Navigate to="/login" replace state={{ from }} />
}

export default function App() {
  return (
    <Routes>
      <Route index element={<Start />} />
      <Route path="login" element={<Login />} />
      <Route element={<SignedIn><AppLayout /></SignedIn>}>
        <Route path="agents" element={<Investigation />} />
        <Route path="overview" element={<Overview />} />
        <Route path="bed-flow" element={<BedFlow />} />
        <Route path="staffing" element={<Staffing />} />
        <Route path="investigation" element={<ToAgents />} />
        <Route path="policies" element={<Policies />} />
        <Route path="inbox" element={<Inbox />} />
        <Route path="reports" element={<Reports />} />
        <Route path="*" element={<Empty>This page does not exist. <Link className="font-medium text-teal-brand underline" to="/">Go to the start page</Link></Empty>} />
      </Route>
    </Routes>
  )
}
