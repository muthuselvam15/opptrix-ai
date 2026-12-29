import { Link } from 'react-router-dom'
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import { cleanSummary, State, Title } from '../components/ui'

async function loadTop() {
  const latest = (await api.searches()).find((s) => s.status === 'COMPLETED' && s.total_leads > 0)
  if (!latest) return undefined
  const all = await api.leads({ search_id: latest.id })
  const top = await Promise.all(all.slice(0, 5).map((l) => api.lead(l.id)))
  return { latest, all, top }
}

const KEYS = [['evidence_of_need', 'Need', '#0A2647'], ['customer_profile_fit', 'Fit', '#144272'],
  ['public_contact', 'Contact', '#205295'], ['record_completeness', 'Completeness', '#2C74B3']] as const

export default function Analysis() {
  const data = useLoad(loadTop, [])
  const d = data.data
  const rows = d?.top.map((l) => ({
    name: l.name.length > 18 ? `${l.name.slice(0, 17)}…` : l.name,
    ...Object.fromEntries(l.score_receipt.map((r) => [r.criterion, r.points_awarded])),
  }))

  return (
    <>
      <Title sub={d ? `Latest completed search: ${d.latest.industry} in ${d.latest.requested_location}` : undefined}>AI business analysis</Title>
      <State loading={data.loading} error={data.error} retry={data.reload} empty={!d && 'No completed search yet.'}>
        {d && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              {(['High', 'Medium', 'Low'] as const).map((t) => (
                <Link key={t} className="card text-center" to={`/leads?search_id=${d.latest.id}&tier=${t}`}>
                  <p className="font-head text-3xl font-bold">{d.all.filter((l) => l.score_tier === t).length}</p>
                  <p className="text-sm text-secondary">{t}</p>
                </Link>
              ))}
            </div>
            <section className="card">
              <h2 className="mb-3 text-xl font-bold">Score breakdown: top 5</h2>
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={rows} layout="vertical">
                  <XAxis type="number" domain={[0, 100]} stroke="#000000" fontSize={12} />
                  <YAxis type="category" dataKey="name" width={120} stroke="#000000" fontSize={11} />
                  <Tooltip contentStyle={{ background: '#FD7979', color: '#000000', border: '1px solid #FFB000' }} />
                  <Legend />
                  {KEYS.map(([key, name, fill]) => <Bar key={key} dataKey={key} name={name} stackId="s" fill={fill} />)}
                </BarChart>
              </ResponsiveContainer>
            </section>
            {d.top.map((l) => (
              <section key={l.id} className="card text-sm">
                <h3 className="font-bold"><Link className="text-teal underline" to={`/leads/${encodeURIComponent(l.id)}`}>{l.name}</Link></h3>
                <p className="mt-1">{cleanSummary(l.analysis_summary)}</p>
                <p className="mt-1 text-xs text-secondary">Source: {l.analysis_source.replace('_', ' ')}</p>
              </section>
            ))}
          </div>
        )}
      </State>
    </>
  )
}
