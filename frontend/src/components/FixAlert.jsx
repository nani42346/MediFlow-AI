import { Wrench } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useApp } from '../hooks/AppContext'
import { canOpen } from '../services/roles'
import { Button } from './ui'

/** Starts the fix for one alert. The agents suggest actions and a manager still approves them.
 *  A policy conflict goes straight to the choice of version. A role that cannot approve can only ask. */
export default function FixAlert({ alert, onGo }) {
  const { user } = useApp()
  const navigate = useNavigate()
  const go = () => {
    onGo?.()
    if (alert.policy_id && user.canDecide && canOpen(user, '/policies')) navigate(`/policies?id=${alert.policy_id}`, { state: { settle: alert.policy_id } })
    else navigate('/agents', { state: { question: alert.question, hospital_id: alert.hospital_id } })
  }
  const label = user.canDecide ? 'Fix this' : 'Ask agents'
  return <Button size="sm" icon={user.canDecide ? Wrench : undefined} className="shrink-0" aria-label={`${label}: ${alert.title}`} onClick={go}>{label}</Button>
}
