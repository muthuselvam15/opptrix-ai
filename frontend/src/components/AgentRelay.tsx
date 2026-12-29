import type { AgentEvent } from '../api/types'

const AGENTS = [
  ['research', 'Research'], ['extraction', 'Extraction'], ['scoring', 'Scoring'],
  ['analysis', 'Analysis'], ['outreach', 'Outreach'],
] as const

const style: Record<string, string> = {
  idle: 'border-dark/15 text-secondary',
  running: 'border-gold text-gold animate-pulse',
  completed: 'border-teal text-teal',
  fallback: 'border-dark/15 bg-coral text-dark',
  error: 'border-dark/15 bg-coral text-dark',
  pending: 'border-dark/15 bg-coral text-secondary',
}

export default function AgentRelay({ events = [] }: { events?: AgentEvent[] }) {
  return (
    <ol className="grid gap-2 sm:grid-cols-5">
      {AGENTS.map(([key, label], i) => {
        const last = [...events].reverse().find((e) => e.agent_name === key)
        const status = last?.status ?? 'idle'
        return (
          <li key={key} className={`rounded-xl border bg-coral p-3 ${style[status]}`}>
            <p className="font-head text-sm font-bold">{i + 1}. {label}</p>
            <p className="text-xs uppercase">{status}</p>
          </li>
        )
      })}
    </ol>
  )
}
