import axios from 'axios'

export const API_BASE = import.meta.env.VITE_API_URL ?? ''

const http = axios.create({ baseURL: API_BASE, timeout: 30000 })

/** Turn any request failure into one readable sentence. */
export function readError(error) {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg.replace(/^Value error, /, '')).join('. ')
  if (typeof detail === 'string') return detail
  if (!error?.response || error.response.status === 502 || error.response.status === 504) return 'The backend is not responding. Start it on port 8000 and try again.'
  return `The server returned an error (${error.response.status}).`
}

const clean = (params = {}) => Object.fromEntries(Object.entries(params ?? {}).filter(([, v]) => v !== '' && v != null))

export const get = (url, params, signal) => http.get(url, { params: clean(params), signal }).then((r) => r.data)
export const post = (url, body) => http.post(url, body).then((r) => r.data)
export const urlWith = (url, params) => `${API_BASE}${url}?${new URLSearchParams(clean(params))}`
