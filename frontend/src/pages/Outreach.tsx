import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import DraftPanel from '../components/DraftPanel'
import { State, Title } from '../components/ui'

export default function Outreach() {
  const [params, setParams] = useSearchParams()
  const leads = useLoad(() => api.leads(), [])
  const id = params.get('lead') ?? leads.data?.[0]?.id ?? ''
  const lead = useLoad(() => (id ? api.lead(id) : Promise.resolve(undefined)), [id])
  return (
    <>
      <Title sub="Editable drafts only. There is no send button.">Email generator</Title>
      <State loading={leads.loading} error={leads.error || lead.error} retry={leads.reload} empty={!leads.data?.length && 'No leads yet.'}>
        <label className="mb-3 block"><span className="label">Lead</span>
          <select className="input" value={id} onChange={(e) => setParams({ lead: e.target.value })}>
            {leads.data?.map((l) => <option key={l.id} value={l.id}>{l.name} · {l.score_total}</option>)}
          </select>
        </label>
        {lead.data?.id === id && <DraftPanel key={id} lead={lead.data} />}
      </State>
    </>
  )
}
