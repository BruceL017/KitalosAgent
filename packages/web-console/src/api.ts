const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'

function getToken(): string | null {
  return localStorage.getItem('ea_token')
}

function buildUrl(url: string, params?: Record<string, string>): string {
  if (url.startsWith('http')) {
    if (!params) return url
    const u = new URL(url)
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        u.searchParams.set(k, v)
      }
    })
    return u.toString()
  }
  const base = API_URL.endsWith('/') ? API_URL.slice(0, -1) : API_URL
  const path = url.startsWith('/') ? url : `/${url}`
  let full = `${base}${path}`
  if (params) {
    const u = new URL(full)
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        u.searchParams.set(k, v)
      }
    })
    full = u.toString()
  }
  return full
}

async function request(method: string, url: string, data?: any, options?: any): Promise<{ data: any }> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Accept': 'application/json',
    ...(options?.headers || {}),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  if (data && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const fetchOptions: RequestInit = {
    method,
    headers,
    ...(data ? { body: JSON.stringify(data) } : {}),
    ...options,
  }

  const res = await fetch(buildUrl(url, options?.params), fetchOptions)

  if (res.status === 401) {
    localStorage.removeItem('ea_token')
    window.location.reload()
    throw new Error('Unauthorized')
  }

  if (!res.ok) {
    const errData = await res.json().catch(() => ({ error: res.statusText }))
    const error: any = new Error(errData.error || `HTTP ${res.status}`)
    error.response = { data: errData, status: res.status }
    throw error
  }

  let resData = null
  try {
    resData = await res.json()
  } catch {
    // empty body
  }
  return { data: resData }
}

export const api = {
  get: (url: string, options?: any) => request('GET', url, undefined, options),
  post: (url: string, data?: any, options?: any) => request('POST', url, data, options),
  patch: (url: string, data?: any, options?: any) => request('PATCH', url, data, options),
  delete: (url: string, options?: any) => request('DELETE', url, undefined, options),
}
