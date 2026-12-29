import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import type { AgentEvent } from '../api/types'
import AgentRelay from '../components/AgentRelay'
import SearchForm from '../components/SearchForm'
import { LeadRow, ModeBadge, State, Title } from '../components/ui'

function Progress({ sid }: { sid: string }) {
  const [events, setEvents] = useState<AgentEvent[]>([])
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    setEvents([]); setDone(false); setError('')
    const source = new EventSource(api.streamUrl(sid), { withCredentials: true })
    source.addEventListener('agent_event', (e) => {
      const ev = JSON.parse((e as MessageEvent).data) as AgentEvent
      setEvents((all) => (all.some((x) => x.id === ev.id) ? all : [...all, ev]))
    })
    source.addEventListener('done', () => { source.close(); setDone(true) })
    // Fires for server "error" events (with data) and for dropped connections (without).
    source.addEventListener('error', (e) => {
      source.close()
      const data = (e as MessageEvent).data
      setError(data ? (JSON.parse(data).message as string) : 'Connection to the research stream was lost.')
    })
    return () => source.close()
  }, [sid, attempt])

  const search = useLoad(() => api.search(sid), [sid, done])
  const leads = useLoad(() => (done ? api.leads({ search_id: sid }) : Promise.resolve([])), [sid, done])

  return (
    <div className="space-y-5">
      <AgentRelay events={events} />
      {error && (
        <div className="card border-dark/30" role="alert">
          <p className="text-sm text-dark">{error}</p>
          <button className="btn-ghost mt-3" onClick={() => setAttempt((a) => a + 1)}>Reconnect</button>
        </div>
      )}
      <ul className="card space-y-1 text-sm" aria-live="polite">
        {events.length === 0 && <li className="text-secondary">Waiting for the agents…</li>}
        {events.map((e) => <li key={e.id}><span className="font-semibold text-gold">{e.agent_name}:</span> {e.message}</li>)}
      </ul>
      {done && search.data && (
        <>
          <div className="card text-sm">
            <p><ModeBadge mode={search.data.data_mode} /> Data location: <b>{search.data.actual_data_location}</b></p>
            {search.data.fallback_notice && <p className="mt-2 text-dark">{search.data.fallback_notice}</p>}
            <p className="mt-2 text-secondary">{search.data.source_attribution}</p>
          </div>
          <State loading={leads.loading} error={leads.error} retry={leads.reload} empty={!leads.data?.length && 'No leads found.'}>
            <ul className="space-y-2">{leads.data?.slice(0, 5).map((l) => <LeadRow key={l.id} lead={l} />)}</ul>
            <Link className="btn" to={`/leads?search_id=${sid}`}>View all leads</Link>
          </State>
        </>
      )}
    </div>
  )
}

export default function Research() {
  const { searchId } = useParams()
  const [params] = useSearchParams()
  const industries = useLoad(api.industries, [])
  return (
    <>
      <Title sub="Each search runs five agents in order.">Business research</Title>
      {searchId ? <Progress key={searchId} sid={searchId} /> : (
        <State loading={industries.loading} error={industries.error} retry={industries.reload}>
          {industries.data && <SearchForm industries={industries.data} initial={params.get('industry') ?? undefined} />}
        </State>
      )}
    </>
  )
}
