import type {
  Draft,
  Industry,
  Language,
  Lead,
  LeadDetail,
  Search,
  SearchInput,
  Stage,
  SubscriptionDetails,
} from './types'

export const API = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

type AuthUser = {
  id: string
  username: string
  email: string
  customer_id: string
  is_active: boolean | number
}

type AuthResponse = {
  message: string
  user: AuthUser
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(API + path, {
      method,
      credentials: 'include',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(`Cannot reach the backend at ${API}. Is it running?`, 0)
  }

  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    const message = Array.isArray(detail)
      ? detail.map((item: { msg?: string }) => item.msg ?? 'Invalid request').join('; ')
      : typeof detail === 'string'
        ? detail
        : `Request failed (${res.status})`
    throw new ApiError(message, res.status)
  }

  return res.json() as Promise<T>
}

const id = encodeURIComponent
const query = (params: Record<string, string>) =>
  new URLSearchParams(Object.entries(params).filter(([, value]) => value)).toString()

export const api = {
  // Authentication. Session tokens remain in HttpOnly cookies, never localStorage.
  register: (body: { username: string; email: string; password: string }) =>
    request<AuthResponse>('/auth/register', 'POST', body),
  login: (body: { credential: string; password: string }) =>
    request<AuthResponse>('/auth/login', 'POST', body),
  me: () => request<{ authenticated: true; user: AuthUser }>('/auth/me'),
  logout: () => request<{ message: string }>('/auth/logout', 'POST'),

  industries: () => request<{ industries: Industry[] }>('/config/industries').then((r) => r.industries),
  createSearch: (input: SearchInput) => request<{ search_id: string }>('/searches', 'POST', input),
  searches: () => request<Search[]>('/searches'),
  search: (sid: string) => request<Search>(`/searches/${id(sid)}`),
  deleteSearch: (sid: string) => request(`/searches/${id(sid)}`, 'DELETE'),
  leads: (params: Record<string, string> = {}) =>
    request<{ items: Lead[] }>(`/leads?${query(params)}`).then((r) => r.items),
  lead: (lid: string) => request<LeadDetail>(`/leads/${id(lid)}`),
  compare: (ids: string) => request<LeadDetail[]>(`/leads/compare?ids=${id(ids)}`),
  setStage: (lid: string, pipeline_stage: Stage) =>
    request<LeadDetail>(`/leads/${id(lid)}/stage`, 'PATCH', { pipeline_stage }),
  verify: (lid: string, body: { criterion: string; confirmed: boolean; note: string; evidence_url?: string }) =>
    request<LeadDetail>(`/leads/${id(lid)}/verify`, 'POST', body),
  generateDraft: (lid: string, language: Language, tone: string, overwrite: boolean) =>
    request<Draft>(`/leads/${id(lid)}/drafts/generate`, 'POST', { language, tone, overwrite }),
  saveDraft: (lid: string, language: Language, subject: string, body: string) =>
    request<Draft>(`/leads/${id(lid)}/drafts/${language}`, 'PUT', { subject, body }),
  csvUrl: (params: Record<string, string>) => `${API}/leads/export.csv?${query(params)}`,
  streamUrl: (sid: string) => `${API}/searches/${id(sid)}/stream`,
  chat: (body: { message: string; history: { role: 'user' | 'assistant'; content: string }[] }) =>
    request<{ message: string }>('/chat', 'POST', body),
  paytmCheckout: (plan_id: 'starter' | 'growth' | 'retail_pro') =>
    request<{ payment_url: string; params: Record<string, string>; demo: boolean; order_id: string }>(
      '/payments/paytm/initiate',
      'POST',
      { plan_id },
    ),
  subscription: () => request<SubscriptionDetails>('/payments/paytm/subscription'),
}
