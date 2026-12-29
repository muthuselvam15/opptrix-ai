import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import { LeadRow, State, Title } from '../components/ui'

export default function Leads() {
  const [params, setParams] = useSearchParams()
  const [selected, setSelected] = useState<string[]>([])
  const filters = Object.fromEntries(
    ['search_id', 'tier', 'stage', 'data_mode', 'q', 'sort'].map((k) => [k, params.get(k) ?? '']),
  )
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
    setSelected([])
  }
  const searches = useLoad(api.searches, [])
  const leads = useLoad(() => api.leads(filters), [params.toString()])

  const select = (key: string, label: string, options: [string, string][]) => (
    <label><span className="label">{label}</span>
      <select className="input" value={filters[key]} onChange={(e) => set(key, e.target.value)}>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </label>
  )
  const all = (values: string[]): [string, string][] => [['', 'All'], ...values.map((v): [string, string] => [v, v])]

  return (
    <>
      <Title sub="Select up to three leads to compare.">Lead dashboard</Title>
      <div className="card mb-4 grid grid-cols-2 gap-3 md:grid-cols-6">
        <label className="col-span-2"><span className="label">Find by name or address</span>
          <input className="input" value={filters.q} onChange={(e) => set('q', e.target.value)} />
        </label>
        <div className="col-span-2">
          {select('search_id', 'Search', [['', 'All searches'], ...(searches.data ?? []).map((s): [string, string] =>
            [s.id, `${s.industry} · ${s.requested_location} · ${new Date(s.created_at).toLocaleTimeString()}`])])}
        </div>
        {select('tier', 'Priority', all(['High', 'Medium', 'Low']))}
        {select('stage', 'Stage', all(['New', 'Contacted', 'Replied', 'Won']))}
        {select('data_mode', 'Data', all(['LIVE', 'SIMULATED']))}
        {select('sort', 'Sort', [['', 'Highest score'], ['score_asc', 'Lowest score'], ['name_asc', 'Name'], ['recent', 'Newest']])}
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="mr-auto text-sm text-secondary">{leads.data?.length ?? 0} leads</span>
        {selected.length >= 2 && <Link className="btn" to={`/compare?ids=${selected.map(encodeURIComponent).join(',')}`}>Compare {selected.length}</Link>}
        <a className="btn-ghost" href={api.csvUrl(filters)}>Export CSV</a>
      </div>
      <State loading={leads.loading && !leads.data} error={leads.error} retry={leads.reload} empty={!leads.data?.length && 'No leads match.'}>
        <ul className="space-y-2">
          {leads.data?.map((l) => (
            <LeadRow key={l.id} lead={l} select={
              <input type="checkbox" className="h-4 w-4 accent-[#FFB000]" aria-label={`Compare ${l.name}`}
                checked={selected.includes(l.id)} disabled={!selected.includes(l.id) && selected.length >= 3}
                onChange={(e) => setSelected((s) => (e.target.checked ? [...s, l.id] : s.filter((x) => x !== l.id)))} />
            } />
          ))}
        </ul>
      </State>
    </>
  )
}
