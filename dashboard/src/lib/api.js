// Talks to Django at /ledger-api (Vite proxy locally, Vercel rewrite in production).
const BASE = '/ledger-api'

// Keep GET replies in memory for a short time, so moving back to a screen is instant.
const cache = new Map()
const CACHE_MS = 30 * 1000

function cookie(name) {
  const match = document.cookie.split('; ').find((c) => c.startsWith(name + '='))
  return match ? decodeURIComponent(match.split('=')[1]) : ''
}

let csrfReady = null
export function ensureCsrf() {
  if (!csrfReady) csrfReady = fetch(`${BASE}/auth/csrf/`, { credentials: 'same-origin' })
  return csrfReady
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

let onLoggedOut = () => {}
export function setLoggedOutHandler(fn) {
  onLoggedOut = fn
}

// Short timeout + few retries: phones fail fast and show a "Try again" button
// instead of hanging. Jitter avoids a retry storm when many calls fail at once.
export async function api(path, { method = 'GET', body, raw = false, headers = {}, retries = 1 } = {}) {
  const cacheable = method === 'GET' && !raw && Object.keys(headers).length === 0
  if (cacheable) {
    const hit = cache.get(path)
    if (hit && Date.now() - hit.at < CACHE_MS) return hit.data
  }
  if (method !== 'GET') await ensureCsrf()
  let lastErr = null
  for (let attempt = 0; attempt <= retries; attempt++) {
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), 8000)
    let res
    try {
      res = await fetch(BASE + path, {
        method,
        credentials: 'same-origin',
        signal: ctrl.signal,
        headers: {
          Accept: 'application/json',
          ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
          ...(method !== 'GET' ? { 'X-CSRFToken': cookie('csrftoken') } : {}),
          ...headers,
        },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      })
    } catch (e) {
      clearTimeout(timer)
      lastErr = new ApiError('No connection to the server. Check the internet and try again.', 0)
      if (attempt < retries) {
        await new Promise((r) => setTimeout(r, 1000 * (attempt + 1) + Math.random() * 500))
        continue
      }
      throw lastErr
    }
    clearTimeout(timer)
    if (raw && res.ok) return res
    const type = res.headers.get('Content-Type') || ''
    const data = type.includes('application/json') ? await res.json().catch(() => ({})) : {}
    if (!res.ok) {
      if (res.status === 403 && /log in|credentials/i.test(data.detail || '') && !path.startsWith('/auth/login')) {
        onLoggedOut()
      }
      // Do not retry auth errors; surface them immediately.
      if (res.status === 401 || res.status === 403) {
        const message = data.detail || `Request failed (${res.status}).`
        throw new ApiError(message, res.status)
      }
      // Retry only on server errors (cold start wake-up).
      if (res.status >= 500 && attempt < retries) {
        await new Promise((r) => setTimeout(r, 1000 * (attempt + 1) + Math.random() * 500))
        continue
      }
      const message =
        data.detail ||
        (res.status >= 500 ? 'The server had a problem. Try again in a minute.' : `Request failed (${res.status}).`)
      throw new ApiError(message, res.status)
    }
    if (method !== 'GET') cache.clear()
    else if (cacheable) cache.set(path, { data, at: Date.now() })
    return data
  }
  throw lastErr || new ApiError('Request failed.', 0)
}

export const get = (path) => api(path)
export const post = (path, body = {}, headers) => api(path, { method: 'POST', body, headers })

// One key per form: if a save is retried after a lost reply, the server returns the first result.
export const newKey = () => crypto.randomUUID()
export const patch = (path, body) => api(path, { method: 'PATCH', body })
export const put = (path, body) => api(path, { method: 'PUT', body })

export const pdfUrl = (id) => `${BASE}/documents/${id}/pdf/`
export const qrUrl = () => `${BASE}/qr.png`
export const uploadUrl = (id, kind) => `${BASE}/uploads/${id}/${kind}/`
export const productPhotoUrl = (p) => (p?.photo ? `${BASE}/products/${p.id}/photo/?v=${encodeURIComponent(p.photo.split('/').pop().replace(/\.jpg$/, ''))}` : '')
export const reportFileUrl = (id) => `${BASE}/reports/${id}/download/`

// POST that returns a PDF (statements); opens it in a new tab.
export async function postForPdf(path, body) {
  await ensureCsrf()
  const res = await fetch(BASE + path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cookie('csrftoken') },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new ApiError(data.detail || 'Could not make the PDF.', res.status)
  }
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}