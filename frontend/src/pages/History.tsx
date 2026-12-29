import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import { ModeBadge, State, Title } from '../components/ui'

export default function History() {
  const searches = useLoad(api.searches, [])
  const [error, setError] = useState('')
  const remove = (id: string) => {
    if (!window.confirm('Delete this search with its leads and drafts?')) return
    api.deleteSearch(id).then(searches.reload).catch((e: Error) => setError(e.message))
  }
  return (
    <>
      <Title>Search history</Title>
      {error && <p className="mb-3 text-dark" role="alert">{error}</p>}
      <State loading={searches.loading} error={searches.error} retry={searches.reload} empty={!searches.data?.length && 'No searches yet.'}>
        <ul className="space-y-2">
          {searches.data?.map((s) => (
            <li key={s.id} className="card flex flex-wrap items-center gap-3">
              <div className="min-w-0 flex-1">
                <p className="font-head">{s.industry} in {s.requested_location} <ModeBadge mode={s.data_mode} /></p>
                <p className="text-xs text-secondary">{s.service_offered} · {s.total_leads} leads · {s.status} · {new Date(s.created_at).toLocaleString()}</p>
              </div>
              <Link className="btn-ghost" to={`/research/${s.id}`}>{s.status === 'PENDING' ? 'Run' : 'Replay'}</Link>
              <Link className="btn-ghost" to={`/leads?search_id=${s.id}`}>Leads</Link>
              <button className="btn-ghost" onClick={() => remove(s.id)}>Delete</button>
            </li>
          ))}
        </ul>
      </State>
    </>
  )
}
