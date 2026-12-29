import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import { State, TierBadge, Title } from '../components/ui'

export default function Compare() {
  const ids = useSearchParams()[0].get('ids') ?? ''
  const leads = useLoad(() => (ids ? api.compare(ids) : Promise.resolve([])), [ids])
  return (
    <>
      <Title sub="Side by side, using the same scoring rules.">Compare leads</Title>
      <State loading={leads.loading} error={leads.error} retry={leads.reload}
        empty={!leads.data?.length && 'Select leads on the dashboard to compare them.'}>
        <div className="grid gap-3 md:grid-cols-3">
          {leads.data?.map((l) => (
            <article key={l.id} className="card text-sm">
              <h2 className="text-lg font-bold"><Link to={`/leads/${encodeURIComponent(l.id)}`}>{l.name}</Link></h2>
              <p className="my-2"><TierBadge tier={l.score_tier} score={l.score_total} /></p>
              {l.score_receipt.map((r) => <p key={r.criterion} className="flex justify-between border-t border-dark/20 py-1"><span>{r.label}</span><span>{r.points_awarded}/{r.max_points}</span></p>)}
              <p className="mt-2 text-secondary">Phone: {l.phone}<br />Email: {l.email}<br />Size: {l.observed_size}</p>
            </article>
          ))}
        </div>
      </State>
    </>
  )
}
