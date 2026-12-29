import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { Industry, SearchInput } from '../api/types'

export default function SearchForm({ industries, initial }: { industries: Industry[]; initial?: string }) {
  const navigate = useNavigate()
  const preset = industries.find((i) => i.id === initial) ?? industries[0]
  const [form, setForm] = useState({
    industry: preset?.id ?? '', location: 'Chennai',
    service_offered: preset?.sample_service ?? '', ideal_customer: preset?.sample_icp ?? '',
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const pick = (industry: string) => {
    const i = industries.find((x) => x.id === industry)!
    setForm((f) => ({ ...f, industry, service_offered: i.sample_service, ideal_customer: i.sample_icp }))
  }

  const start = async (force_demo: boolean) => {
    const input: SearchInput = { ...form, force_demo }
    if ([input.location, input.service_offered, input.ideal_customer].some((v) => v.trim().length < 2)) {
      setError('Fill in every field.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const { search_id } = await api.createSearch(input)
      navigate(`/research/${search_id}`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <form className="card grid gap-3 sm:grid-cols-2" onSubmit={(e: FormEvent) => { e.preventDefault(); void start(false) }}>
      <label><span className="label">Industry</span>
        <select className="input" value={form.industry} onChange={(e) => pick(e.target.value)}>
          {industries.map((i) => <option key={i.id} value={i.id}>{i.label}</option>)}
        </select>
      </label>
      <label><span className="label">Location</span>
        <input className="input" required maxLength={120} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
      </label>
      <label><span className="label">Service you offer</span>
        <input className="input" required maxLength={300} value={form.service_offered} onChange={(e) => setForm({ ...form, service_offered: e.target.value })} />
      </label>
      <label><span className="label">Ideal customer</span>
        <input className="input" required maxLength={300} value={form.ideal_customer} onChange={(e) => setForm({ ...form, ideal_customer: e.target.value })} />
      </label>
      {error && <p className="text-sm text-dark sm:col-span-2" role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button className="btn" disabled={busy}>{busy ? 'Starting…' : 'Find opportunities'}</button>
        <button type="button" className="btn-ghost" disabled={busy} onClick={() => void start(true)}>Try demo data</button>
      </div>
    </form>
  )
}
