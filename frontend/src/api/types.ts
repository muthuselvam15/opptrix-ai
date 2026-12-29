export type Tier = 'High' | 'Medium' | 'Low'
export type Stage = 'New' | 'Contacted' | 'Replied' | 'Won'
export type Language = 'en' | 'ta'

export interface Industry {
  id: string; label: string; tagline: string; description: string
  sample_service: string; sample_icp: string
}
export interface AgentEvent {
  id: number; agent_name: 'research' | 'extraction' | 'scoring' | 'analysis' | 'outreach'
  status: 'pending' | 'running' | 'completed' | 'fallback' | 'error'
  message: string
}
export interface Search {
  id: string; industry: string; requested_location: string; actual_data_location: string
  service_offered: string; ideal_customer: string; data_mode: 'LIVE' | 'SIMULATED'
  source_attribution: string; fallback_notice: string | null; fallback_reason: string | null
  total_leads: number; status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED'; created_at: string
}
export interface Lead {
  id: string; search_id: string; name: string; industry: string; location: string; address: string
  website: string; phone: string; email: string; source_name: string; source_url: string
  data_mode: 'LIVE' | 'SIMULATED'; observed_size: string; score_total: number; score_tier: Tier
  analysis_source: 'gemini' | 'template' | 'not_run'; pipeline_stage: Stage
}
export interface ReceiptItem {
  criterion: 'evidence_of_need' | 'customer_profile_fit' | 'public_contact' | 'record_completeness'
  label: string; points_awarded: number; max_points: number; verification_status: string; reason: string
  evidence_refs: { label: string; url: string }[]
}
export interface Draft {
  id: string; language: Language; source: 'gemini' | 'template'
  subject: string; body: string; is_edited: boolean
}
export interface LeadDetail extends Lead {
  score_receipt: ReceiptItem[]; analysis_summary: string
  opportunities: { title: string; detail: string; evidence_quote: string; source_url: string }[]
  missing_fields: string[]; drafts: Draft[]
}
export interface SearchInput {
  industry: string; location: string; service_offered: string; ideal_customer: string; force_demo: boolean
}

export interface RenewalHistory {
  payment_order_id: string
  plan_id: string
  previous_expiry: string | null
  renewed_at: string
  new_expiry: string
  amount: string
  renewal_type: 'initial' | 'renewal'
}

export interface SubscriptionDetails {
  active: boolean
  plan_id: string | null
  status: string
  started_at: string | null
  expires_at: string | null
  last_payment_order_id: string | null
  renewal_history: RenewalHistory[]
}
