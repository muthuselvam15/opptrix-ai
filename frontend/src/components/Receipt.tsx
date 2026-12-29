import { useState } from 'react'
import { api } from '../api/client'
import type { LeadDetail, ReceiptItem } from '../api/types'
import { ExtLink, safeUrl } from './ui'

function Line({ leadId, item, onChange }: { leadId: string; item: ReceiptItem; onChange: (l: LeadDetail) => void }) {
  const [open, setOpen] = useState(false)
  const [note, setNote] = useState('')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const verified = item.verification_status === 'user_verified'
  const canVerify = item.criterion === 'evidence_of_need' || item.criterion === 'customer_profile_fit'

  const send = async (confirmed: boolean) => {
    if (confirmed && !note.trim()) return setError('Write what you checked.')
    if (url.trim() && !safeUrl(url.trim())) return setError('The link must start with http:// or https://')
    setBusy(true); setError('')
    try {
      onChange(await api.verify(leadId, {
        criterion: item.criterion, confirmed,
        note: confirmed ? note.trim() : 'Verification undone by user',
        ...(url.trim() ? { evidence_url: url.trim() } : {}),
      }))
      setOpen(false); setNote(''); setUrl('')
    } catch (e) { setError((e as Error).message) }
    setBusy(false)
  }

  return (
    <li className="border-t border-dashed border-dark/20 py-3">
      <div className="flex justify-between gap-3 font-head">
        <span>{item.label}</span><span className="text-gold">{item.points_awarded}/{item.max_points}</span>
      </div>
      <p className="mt-1 text-sm text-secondary">{item.reason}</p>
      <p className="mt-1 text-xs uppercase text-secondary">{item.verification_status.replace('_', ' ')}</p>
      {item.evidence_refs.map((r, i) => <p key={i} className="text-xs">{r.label}: <ExtLink url={r.url} /></p>)}
      {verified ? <button className="btn-ghost mt-2" disabled={busy} onClick={() => void send(false)}>Undo verification</button>
        : canVerify && !open && <button className="btn-ghost mt-2" onClick={() => setOpen(true)}>Mark as verified</button>}
      {open && !verified && (
        <div className="mt-2 space-y-2">
          <p className="text-xs text-secondary">Only confirm what you have checked yourself. This gives the full {item.max_points} points.</p>
          <textarea className="input" rows={3} maxLength={500} aria-label="Verification note" placeholder="What did you check?" value={note} onChange={(e) => setNote(e.target.value)} />
          <input className="input" aria-label="Evidence link" placeholder="Evidence link (optional)" value={url} onChange={(e) => setUrl(e.target.value)} />
          <div className="flex gap-2">
            <button className="btn" disabled={busy} onClick={() => void send(true)}>Confirm</button>
            <button className="btn-ghost" onClick={() => { setOpen(false); setError('') }}>Cancel</button>
          </div>
        </div>
      )}
      {error && <p className="mt-2 text-sm text-dark" role="alert">{error}</p>}
    </li>
  )
}

export default function Receipt({ lead, onChange }: { lead: LeadDetail; onChange: (l: LeadDetail) => void }) {
  return (
    <section className="card">
      <h2 className="mb-2 text-xl font-bold">Score Receipt</h2>
      <ul>{lead.score_receipt.map((i) => <Line key={i.criterion} leadId={lead.id} item={i} onChange={onChange} />)}</ul>
      <p className="flex justify-between border-t-2 border-gold pt-3 font-head text-lg font-bold">
        <span>Total</span><span>{lead.score_total}/100 · {lead.score_tier}</span>
      </p>
    </section>
  )
}
