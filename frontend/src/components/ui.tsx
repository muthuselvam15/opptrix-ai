import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { Lead, Tier } from '../api/types'

export const tierColor: Record<Tier, string> = { High: '#12C7B5', Medium: '#FFB000', Low: '#FF5D73' }

export const safeUrl = (u: string) => (/^https?:\/\//i.test(u) ? u : undefined)

export function ExtLink({ url, children }: { url: string; children?: ReactNode }) {
  const href = safeUrl(url)
  if (!href) return <span className="break-all text-secondary">{url}</span>
  return <a href={href} target="_blank" rel="noreferrer noopener" className="break-all text-teal underline">{children ?? url}</a>
}

export function TierBadge({ tier, score }: { tier: Tier; score: number }) {
  return (
    <span className="whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold text-dark" style={{ background: tierColor[tier] }}>
      {tier} · {score}
    </span>
  )
}

export function ModeBadge({ mode }: { mode: 'LIVE' | 'SIMULATED' }) {
  return (
    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${mode === 'LIVE' ? 'border-teal text-teal' : 'border-dark text-dark'}`}>
      {mode}
    </span>
  )
}

export function Title({ children, sub }: { children: ReactNode; sub?: string }) {
  return (
    <header className="mb-5">
      <h1 className="text-2xl font-bold sm:text-3xl">{children}</h1>
      {sub && <p className="mt-1 text-sm text-secondary">{sub}</p>}
    </header>
  )
}

export function State({ loading, error, empty, retry, children }: {
  loading?: boolean; error?: string; empty?: string | false; retry?: () => void; children?: ReactNode
}) {
  if (loading) return <div className="card animate-pulse text-sm text-secondary" role="status">Loading…</div>
  if (error) return (
    <div className="card border-dark/30 text-sm" role="alert">
      <p className="text-dark">{error}</p>
      {retry && <button className="btn-ghost mt-3" onClick={retry}>Retry</button>}
    </div>
  )
  if (empty) return <div className="card text-sm text-secondary">{empty} <Link className="text-dark underline" to="/research">Start a search</Link></div>
  return <>{children}</>
}

export function LeadRow({ lead, select }: { lead: Lead; select?: ReactNode }) {
  return (
    <li className="card flex items-center gap-3">
      {select}
      <Link to={`/leads/${encodeURIComponent(lead.id)}`} className="min-w-0 flex-1">
        <p className="truncate font-head font-medium">{lead.name}</p>
        <p className="truncate text-xs text-secondary">{lead.address !== 'Not available' ? lead.address : lead.location} · {lead.pipeline_stage}</p>
      </Link>
      <ModeBadge mode={lead.data_mode} />
      <TierBadge tier={lead.score_tier} score={lead.score_total} />
    </li>
  )
}

/** Hides the backend's internal error prefix; the "template" source label still shows. */
export const cleanSummary = (s: string) => s.replace(/^\[Template Analysis[^\]]*\]\s*/, '')
