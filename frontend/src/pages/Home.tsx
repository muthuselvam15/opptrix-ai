
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useLoad } from '../api/hooks'
import SearchForm from '../components/SearchForm'
import type { Lead, Search } from '../api/types'

const FAQ = [
  [
    'Where does the data come from?',
    'Live searches use OpenStreetMap, which can be incomplete or outdated. If live research fails, clearly labelled simulated records are shown.',
  ],
  [
    'How is a lead scored?',
    'Fixed rules in code: evidence of need 40, customer fit 30, public contact 20, completeness 10. Every point shows its reason.',
  ],
  [
    'Does it send emails?',
    'No. It only creates drafts that you can edit and copy.',
  ],
]

const stages = ['New', 'Contacted', 'Replied', 'Won'] as const

function formatDate(value: string) {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return 'Date unavailable'

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

function statusStyle(status: string) {
  switch (status) {
    case 'COMPLETED':
      return 'bg-[#EBF2E8] text-[#006C46]'
    case 'RUNNING':
      return 'bg-[#FFF3D6] text-[#9C6F00]'
    case 'FAILED':
      return 'bg-[#FCE8E8] text-[#BA1A1A]'
    default:
      return 'bg-[#EEEEEE] text-[#333333]'
  }
}

function SectionHeading({
  eyebrow,
  title,
  detail,
}: {
  eyebrow: string
  title: string
  detail?: string
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-[#666666]">
          {eyebrow}
        </p>
        <h2 className="mt-1 font-head text-xl font-bold text-black sm:text-2xl">
          {title}
        </h2>
        {detail && (
          <p className="mt-1 text-sm text-[#555555]">{detail}</p>
        )}
      </div>
    </div>
  )
}

function MetricCard({
  label,
  value,
  description,
  unavailable = false,
}: {
  label: string
  value: string | number
  description: string
  unavailable?: boolean
}) {
  return (
    <article className="rounded-2xl border border-[#999999] bg-white p-5">
      <p className="text-xs font-semibold uppercase tracking-wider text-[#555555]">
        {label}
      </p>

      <p className="mt-4 font-head text-3xl font-bold tracking-tight text-black">
        {value}
      </p>

      <p className={`mt-2 text-xs ${unavailable ? 'text-[#9C6F00]' : 'text-[#555555]'}`}>
        {description}
      </p>
    </article>
  )
}

function LeadCard({ lead, rank }: { lead: Lead; rank?: number }) {
  return (
    <Link
      to={`/leads/${encodeURIComponent(lead.id)}`}
      className="flex items-center gap-3 rounded-xl border border-[#CCCCCC] bg-white p-3 transition hover:border-[#8AA880] hover:bg-[#EBF2E8]"
    >
      {rank !== undefined && (
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EBF2E8] font-mono text-sm font-bold text-[#1E3317]">
          {String(rank).padStart(2, '0')}
        </span>
      )}

      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-bold text-black">{lead.name}</p>
        <p className="mt-1 truncate text-xs text-[#555555]">
          {lead.industry} · {lead.location}
        </p>
      </div>

      <div className="shrink-0 text-right">
        <p className="font-mono text-sm font-bold text-[#1E3317]">
          {lead.score_total}
        </p>
        <span className="text-[10px] font-semibold uppercase text-[#555555]">
          {lead.score_tier}
        </span>
      </div>
    </Link>
  )
}

export default function Home() {
  const industries = useLoad(api.industries, [])
  const searches = useLoad(api.searches, [])
  const leads = useLoad(api.leads, [])

  const [picked, setPicked] = useState<string>()

  const sortedSearches = useMemo(
    () =>
      [...(searches.data ?? [])].sort(
        (a, b) =>
          new Date(b.created_at).getTime() -
          new Date(a.created_at).getTime(),
      ),
    [searches.data],
  )

  const sortedLeads = useMemo(
    () =>
      [...(leads.data ?? [])].sort(
        (a, b) => b.score_total - a.score_total,
      ),
    [leads.data],
  )

  const totalLeads = leads.data?.length ?? 0

  const qualifiedLeads =
    leads.data?.filter((lead) => lead.score_tier === 'High').length ?? 0

  const researchCount = searches.data?.length ?? 0

  const industryBreakdown = useMemo(() => {
    const counts = new Map<string, number>()

    for (const lead of leads.data ?? []) {
      counts.set(lead.industry, (counts.get(lead.industry) ?? 0) + 1)
    }

    return [...counts.entries()].sort((a, b) => b[1] - a[1])
  }, [leads.data])

  const stageCounts = useMemo(
    () =>
      stages.map((stage) => ({
        stage,
        count:
          leads.data?.filter((lead) => lead.pipeline_stage === stage).length ?? 0,
      })),
    [leads.data],
  )

  const newLeads = useMemo(
    () =>
      sortedLeads.filter((lead) => lead.pipeline_stage === 'New').slice(0, 5),
    [sortedLeads],
  )

  const searchError = searches.error
  const leadError = leads.error

  return (
    <main className="space-y-7 pb-8">

      {/* WELCOME PANEL */}

      <section
        id="dashboard-welcome"
        className="overflow-hidden rounded-2xl border border-[#999999] bg-[#A1BC98] p-6 sm:p-8"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="font-mono text-[10px] font-bold uppercase tracking-[0.25em] text-[#1E3317]">
              OPPTRIX AI / BUSINESS INTELLIGENCE
            </p>

            <h1 className="mt-3 font-head text-3xl font-bold tracking-tight text-black sm:text-5xl">
              Opportunity
              <br />
              Intelligence.
            </h1>

            <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#222222]">
              Discover businesses, evaluate opportunities and manage your
              lead pipeline through intelligent multi-agent research.
            </p>
          </div>

        </div>

        <div className="mt-7 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() =>
              document.getElementById('new-research')?.scrollIntoView({
                behavior: 'smooth',
              })
            }
            className="rounded-lg bg-[#313E17] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#1E3317]"
          >
            + Start new research
          </button>

          <Link
            to="/research"
            className="rounded-lg border border-[#1E3317] px-5 py-3 text-sm font-semibold text-[#1E3317] transition hover:bg-[#EBF2E8]"
          >
            Research history →
          </Link>
        </div>
      </section>

      {/* KPI CARDS */}

      <section>
        <SectionHeading
          eyebrow="Workspace overview"
          title="Performance Overview"
          detail="Metrics calculated from available backend records."
        />

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            label="Total leads discovered"
            value={leads.loading ? '...' : leadError ? '—' : totalLeads}
            description="All available lead records"
          />

          <MetricCard
            label="Qualified leads"
            value={leads.loading ? '...' : leadError ? '—' : qualifiedLeads}
            description="High-tier scored leads"
          />

          <MetricCard
            label="Research activity"
            value={searches.loading ? '...' : searchError ? '—' : researchCount}
            description="Total recorded searches"
          />

          <MetricCard
            label="Agent relay health"
            value="N/A"
            description="Agent event API not available"
            unavailable
          />
        </div>

        {(leadError || searchError) && (
          <p className="mt-3 text-xs text-[#BA1A1A]" role="alert">
            {leadError && `Lead data: ${leadError} `}
            {searchError && `Search data: ${searchError}`}
          </p>
        )}
      </section>

      {/* RESEARCH FORM AND INDUSTRIES */}

      <section
        id="new-research"
        className="grid items-start gap-6 xl:grid-cols-[1.35fr_0.65fr]"
      >
        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Research workspace"
            title="Discover Opportunities"
            detail="Configure your target market and start business research."
          />

          {industries.loading && (
            <p className="text-sm text-[#555555]">Loading industries...</p>
          )}

          {industries.error && (
            <div className="text-sm text-[#BA1A1A]">
              {industries.error}
              <button
                type="button"
                className="ml-2 underline"
                onClick={industries.reload}
              >
                Retry
              </button>
            </div>
          )}

          {industries.data && (
            <SearchForm
              key={picked}
              industries={industries.data}
              initial={picked}
            />
          )}
        </div>

        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Target markets"
            title="Industries"
            detail="Choose an industry to prefill your research form."
          />

          <div className="space-y-3">
            {industries.data?.map((industry, index) => (
              <button
                key={industry.id}
                type="button"
                onClick={() => {
                  setPicked(industry.id)
                  document.getElementById('new-research')?.scrollIntoView({
                    behavior: 'smooth',
                  })
                }}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  picked === industry.id
                    ? 'border-[#313E17] bg-[#EBF2E8]'
                    : 'border-[#CCCCCC] bg-white hover:border-[#8AA880] hover:bg-[#EBF2E8]'
                }`}
              >
                <div className="flex items-center gap-3">
                  <span className="font-mono text-xs text-[#777777]">
                    {String(index + 1).padStart(2, '0')}
                  </span>

                  <span className="flex-1 text-sm font-bold text-black">
                    {industry.label}
                  </span>

                  <span className="text-xs font-semibold text-[#313E17]">
                    Select →
                  </span>
                </div>

                <p className="mt-2 pl-7 text-xs text-[#555555]">
                  {industry.tagline}
                </p>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* TOP OPPORTUNITIES AND RECENT SEARCHES */}

      <section className="grid gap-6 xl:grid-cols-2">

        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Highest scoring leads"
            title="Top 3 Opportunities"
            detail="Ranked by actual backend scoring."
          />

          {leads.loading ? (
            <p className="text-sm text-[#555555]">Loading opportunities...</p>
          ) : leadError ? (
            <p className="text-sm text-[#BA1A1A]">{leadError}</p>
          ) : sortedLeads.length === 0 ? (
            <p className="rounded-xl bg-[#EBF2E8] p-5 text-sm text-[#555555]">
              No opportunities available yet. Start a research search to
              discover businesses.
            </p>
          ) : (
            <div className="space-y-3">
              {sortedLeads.slice(0, 3).map((lead, index) => (
                <LeadCard key={lead.id} lead={lead} rank={index + 1} />
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Research history"
            title="Recent Searches"
            detail="Your latest research operations."
          />

          {searches.loading ? (
            <p className="text-sm text-[#555555]">Loading searches...</p>
          ) : searchError ? (
            <p className="text-sm text-[#BA1A1A]">{searchError}</p>
          ) : sortedSearches.length === 0 ? (
            <p className="rounded-xl bg-[#EBF2E8] p-5 text-sm text-[#555555]">
              No searches recorded yet.
            </p>
          ) : (
            <div className="space-y-3">
              {sortedSearches.slice(0, 5).map((search: Search) => (
                <Link
                  key={search.id}
                  to={`/research/${search.id}`}
                  className="block rounded-xl border border-[#CCCCCC] bg-white p-3 transition hover:border-[#8AA880] hover:bg-[#EBF2E8]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-bold text-black">
                      {search.industry}
                    </p>

                    <span
                      className={`rounded-full px-2 py-1 text-[10px] font-bold ${statusStyle(search.status)}`}
                    >
                      {search.status}
                    </span>
                  </div>

                  <p className="mt-1 text-xs text-[#555555]">
                    {search.requested_location} · {search.total_leads} leads
                  </p>

                  <p className="mt-2 font-mono text-[10px] text-[#777777]">
                    {formatDate(search.created_at)}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* AGENT RELAY STATUS */}

      <section className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
        <SectionHeading
          eyebrow="Multi-agent architecture"
          title="Agent Relay Status"
          detail="Five-agent pipeline configured for business research."
        />

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            ['01', 'Research', 'research'],
            ['02', 'Extraction', 'extraction'],
            ['03', 'Scoring', 'scoring'],
            ['04', 'Analysis', 'analysis'],
            ['05', 'Outreach', 'outreach'],
          ].map(([number, name, key]) => (
            <div
              key={key}
              className="rounded-xl border border-[#CCCCCC] bg-[#EBF2E8] p-4"
            >
              <p className="font-mono text-xs text-[#555555]">{number}</p>

              <h3 className="mt-3 text-sm font-bold text-black">{name}</h3>

              <p className="mt-2 text-[10px] font-semibold uppercase tracking-wider text-[#777777]">
                {key} agent
              </p>

              <p className="mt-3 border-t border-[#A1BC98] pt-2 text-[10px] text-[#9C6F00]">
                Runtime status unavailable
              </p>
            </div>
          ))}
        </div>

        <p className="mt-4 text-xs text-[#777777]">
          Agent execution events are not exposed by the current frontend API
          client. Runtime health is therefore not inferred from configuration.
        </p>
      </section>

      {/* INDUSTRY PIPELINE AND ACTIVITY TIMELINE */}

      <section className="grid gap-6 xl:grid-cols-2">

        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Market distribution"
            title="Industry Pipeline Breakdown"
            detail="Distribution based on discovered lead records."
          />

          {leads.loading ? (
            <p className="text-sm text-[#555555]">Loading pipeline...</p>
          ) : leadError ? (
            <p className="text-sm text-[#BA1A1A]">{leadError}</p>
          ) : industryBreakdown.length === 0 ? (
            <p className="rounded-xl bg-[#EBF2E8] p-5 text-sm text-[#555555]">
              Industry breakdown will appear after leads are discovered.
            </p>
          ) : (
            <div className="space-y-5">
              {industryBreakdown.map(([industry, count]) => (
                <div key={industry}>
                  <div className="mb-2 flex justify-between gap-3 text-sm">
                    <span className="font-semibold text-black">{industry}</span>
                    <span className="font-mono text-xs text-[#555555]">
                      {count} leads
                    </span>
                  </div>

                  <div className="h-2 overflow-hidden rounded-full bg-[#EEEEEE]">
                    <div
                      className="h-full rounded-full bg-[#8AA880]"
                      style={{
                        width: `${totalLeads > 0 ? (count / totalLeads) * 100 : 0}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <SectionHeading
            eyebrow="Research operations"
            title="AI Activity Timeline"
            detail="Recent research operations. Agent-level events are unavailable."
          />

          {searches.loading ? (
            <p className="text-sm text-[#555555]">Loading activity...</p>
          ) : searchError ? (
            <p className="text-sm text-[#BA1A1A]">{searchError}</p>
          ) : sortedSearches.length === 0 ? (
            <p className="rounded-xl bg-[#EBF2E8] p-5 text-sm text-[#555555]">
              Activity will appear when your first research operation starts.
            </p>
          ) : (
            <div className="space-y-4">
              {sortedSearches.slice(0, 5).map((search) => (
                <div key={search.id} className="flex gap-3">
                  <div className="mt-1 flex flex-col items-center">
                    <span className="h-3 w-3 rounded-full bg-[#8AA880]" />
                    <span className="mt-1 h-full min-h-8 w-px bg-[#CCCCCC]" />
                  </div>

                  <div className="min-w-0 flex-1 pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-bold text-black">
                        {search.industry} research
                      </p>

                      <span
                        className={`rounded-full px-2 py-1 text-[10px] font-bold ${statusStyle(search.status)}`}
                      >
                        {search.status}
                      </span>
                    </div>

                    <p className="mt-1 text-xs text-[#555555]">
                      {search.requested_location} · {search.total_leads} leads
                    </p>

                    <p className="mt-1 font-mono text-[10px] text-[#777777]">
                      {formatDate(search.created_at)}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* OUTREACH READINESS */}

      <section className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
        <SectionHeading
          eyebrow="Lead management"
          title="Outreach Readiness Queue"
          detail="Actual lead distribution across the existing pipeline stages."
        />

        {leads.loading ? (
          <p className="text-sm text-[#555555]">Loading outreach pipeline...</p>
        ) : leadError ? (
          <p className="text-sm text-[#BA1A1A]">{leadError}</p>
        ) : (
          <>
            <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {stageCounts.map(({ stage, count }) => (
                <div
                  key={stage}
                  className="rounded-xl border border-[#CCCCCC] bg-[#EBF2E8] p-4"
                >
                  <p className="text-xs font-semibold text-[#555555]">
                    {stage}
                  </p>

                  <p className="mt-2 font-head text-2xl font-bold text-[#1E3317]">
                    {count}
                  </p>

                  <p className="mt-1 text-[10px] text-[#555555]">
                    Lead records
                  </p>
                </div>
              ))}
            </div>

            <div className="border-t border-[#CCCCCC] pt-5">
              <h3 className="mb-3 text-sm font-bold text-black">
                New leads in the pipeline
              </h3>

              {newLeads.length === 0 ? (
                <p className="rounded-xl bg-[#EBF2E8] p-4 text-sm text-[#555555]">
                  No leads currently have the New pipeline stage.
                </p>
              ) : (
                <div className="space-y-3">
                  {newLeads.map((lead) => (
                    <LeadCard key={lead.id} lead={lead} />
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>

      {/* FAQ */}

      <section className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
        <SectionHeading
          eyebrow="Documentation"
          title="Frequently Asked Questions"
        />

        <div className="space-y-2">
          {FAQ.map(([question, answer]) => (
            <details
              key={question}
              className="rounded-xl border border-[#CCCCCC] p-4"
            >
              <summary className="cursor-pointer text-sm font-semibold text-black">
                {question}
              </summary>

              <p className="mt-3 text-sm leading-relaxed text-[#555555]">
                {answer}
              </p>
            </details>
          ))}
        </div>
      </section>

    </main>
  )
}
