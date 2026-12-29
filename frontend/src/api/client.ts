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
  constructor(message: string, public status: number) { super(message) }
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(API + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(`Cannot reach the backend at ${API}. Is it running?`, 0)
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    const msg = Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join('; ') : detail
    throw new ApiError(msg || `Request failed (${res.status})`, res.status)
  }
  return res.json() as Promise<T>
}

const id = encodeURIComponent
const query = (p: Record<string, string>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v)).toString()

export const api = {
  industries: () => request<{ industries: Industry[] }>('/config/industries').then((r) => r.industries),
  createSearch: (input: SearchInput) => request<{ search_id: string }>('/searches', 'POST', input),
  searches: () => request<Search[]>('/searches'),
  search: (sid: string) => request<Search>(`/searches/${id(sid)}`),
  deleteSearch: (sid: string) => request(`/searches/${id(sid)}`, 'DELETE'),
  leads: (p: Record<string, string> = {}) =>
    request<{ items: Lead[] }>(`/leads?${query(p)}`).then((r) => r.items),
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
  csvUrl: (p: Record<string, string>) => `${API}/leads/export.csv?${query(p)}`,
  streamUrl: (sid: string) => `${API}/searches/${id(sid)}/stream`,
  chat: (body: { message: string; history: { role: 'user' | 'assistant'; content: string }[] }) =>
    request<{ message: string }>('/chat', 'POST', body),
  paytmCheckout: (
    plan_id: 'starter' | 'growth' | 'retail_pro',
    customer_id: string,
  ) =>
    request<{ payment_url: string; params: Record<string, string>; demo: boolean }>(
      '/payments/paytm/initiate',
      'POST',
      { plan_id, customer_id },
    ),
  subscription: (customer_id: string) =>
    request<SubscriptionDetails>(
      `/payments/paytm/subscription?customer_id=${encodeURIComponent(customer_id)}`,
    ),
}
