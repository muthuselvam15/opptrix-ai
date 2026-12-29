import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import type { Stage } from '../api/types'
import DraftPanel from '../components/DraftPanel'
import Receipt from '../components/Receipt'
import { cleanSummary, ExtLink, ModeBadge, State, TierBadge, Title } from '../components/ui'

export default function LeadDetails() {
  const { leadId = '' } = useParams()
  const lead = useLoad(() => api.lead(leadId), [leadId])
  const [error, setError] = useState('')
  const l = lead.data?.id === leadId ? lead.data : undefined

  return (
    <State loading={lead.loading && !l} error={lead.error} retry={lead.reload}>
      {l && (
        <div className="space-y-4">
          <Title sub={`${l.industry} · ${l.location}`}>{l.name}</Title>
          <p className="flex gap-2"><ModeBadge mode={l.data_mode} /><TierBadge tier={l.score_tier} score={l.score_total} /></p>
          <section className="card grid gap-2 text-sm sm:grid-cols-2">
            <p>Address: {l.address}</p>
            <p>Website: <ExtLink url={l.website} /></p>
            <p>Phone: {l.phone}</p>
            <p>Email: {l.email}</p>
            <p>Size: {l.observed_size}</p>
            <p>Source: <ExtLink url={l.source_url}>{l.source_name}</ExtLink></p>
            <label><span className="label">Pipeline stage</span>
              <select className="input" value={l.pipeline_stage} onChange={(e) => {
                setError('')
                api.setStage(l.id, e.target.value as Stage).then(lead.setData).catch((x: Error) => setError(x.message))
              }}>
                {['New', 'Contacted', 'Replied', 'Won'].map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
            {error && <p className="text-dark" role="alert">{error}</p>}
          </section>
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <Receipt lead={l} onChange={lead.setData} />
            <div className="space-y-4">
              <section className="card text-sm">
                <h2 className="mb-2 text-xl font-bold">AI analysis <span className="text-xs text-secondary">({l.analysis_source.replace('_', ' ')})</span></h2>
                <p>{cleanSummary(l.analysis_summary)}</p>
                {l.opportunities.map((o, i) => (
                  <div key={i} className="mt-3 border-l-2 border-gold pl-3">
                    <p className="font-semibold">{o.title}</p><p>{o.detail}</p>
                    <p className="text-secondary">Evidence: {o.evidence_quote}</p><ExtLink url={o.source_url} />
                  </div>
                ))}
                <p className="mt-3 text-xs text-secondary">Written during the search. It does not change when you verify something.</p>
              </section>
              <DraftPanel key={l.id} lead={l} />
            </div>
          </div>
        </div>
      )}
    </State>
  )
}
