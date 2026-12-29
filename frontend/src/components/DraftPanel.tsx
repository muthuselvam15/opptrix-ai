import { useState } from 'react'
import { api, ApiError } from '../api/client'
import type { Draft, Language, LeadDetail } from '../api/types'

export default function DraftPanel({ lead }: { lead: LeadDetail }) {
  const [drafts, setDrafts] = useState<Draft[]>(lead.drafts)
  const [language, setLanguage] = useState<Language>('en')
  const [tone, setTone] = useState('consultative')
  const saved = drafts.find((d) => d.language === language)
  const [edits, setEdits] = useState<Partial<Record<Language, { subject: string; body: string }>>>({})
  const current = edits[language] ?? saved
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; bad?: boolean }>()

  const keep = (d: Draft) => {
    setDrafts((all) => [...all.filter((x) => x.language !== d.language), d])
    setEdits((e) => ({ ...e, [d.language]: undefined }))
  }
  const run = async (action: () => Promise<string>) => {
    setBusy(true); setMessage(undefined)
    try {
      const text = await action()
      if (text) setMessage({ text })
    } catch (e) { setMessage({ text: (e as Error).message, bad: true }) }
    setBusy(false)
  }

  const generate = () => run(async () => {
    if (edits[language] && !window.confirm('Discard your unsaved changes?')) return ''
    try {
      keep(await api.generateDraft(lead.id, language, tone, false))
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 409) throw e
      if (!window.confirm('Replace your edited draft?')) return ''
      keep(await api.generateDraft(lead.id, language, tone, true))
    }
    return 'Draft ready. Read it before you use it.'
  })

  return (
    <section className="card space-y-3">
      <h2 className="text-xl font-bold">Outreach draft</h2>
      <div className="flex flex-wrap gap-2">
        <select className="input !w-auto" aria-label="Language" value={language} onChange={(e) => { setLanguage(e.target.value as Language); setMessage(undefined) }}>
          <option value="en">English</option><option value="ta">தமிழ்</option>
        </select>
        <select className="input !w-auto" aria-label="Tone" value={tone} onChange={(e) => setTone(e.target.value)}>
          <option value="consultative">Consultative</option><option value="concise">Concise</option>
        </select>
        <button className="btn" disabled={busy} onClick={() => void generate()}>{busy ? 'Working…' : saved ? 'Regenerate' : 'Generate draft'}</button>
      </div>
      {current ? (
        <>
          {saved && <p className="text-xs text-secondary">Source: <span className={saved.source === 'template' ? 'text-dark' : 'text-dark'}>{saved.source}</span>{saved.is_edited && ' · edited'}</p>}
          <input className="input" aria-label="Subject" maxLength={200} value={current.subject}
            onChange={(e) => setEdits({ ...edits, [language]: { subject: e.target.value, body: current.body } })} />
          <textarea className="input" aria-label="Message" rows={10} maxLength={5000} value={current.body}
            onChange={(e) => setEdits({ ...edits, [language]: { subject: current.subject, body: e.target.value } })} />
          <div className="flex gap-2">
            <button className="btn" disabled={busy || !edits[language] || !current.subject.trim() || !current.body.trim()}
              onClick={() => void run(async () => { keep(await api.saveDraft(lead.id, language, current.subject, current.body)); return 'Saved.' })}>Save</button>
            <button className="btn-ghost" onClick={() => void run(async () => { await navigator.clipboard.writeText(`${current.subject}\n\n${current.body}`); return 'Copied.' })}>Copy</button>
          </div>
        </>
      ) : <p className="text-sm text-secondary">No draft yet. Nothing is ever sent automatically.</p>}
      {message && <p className="text-sm text-dark" role="status">{message.text}</p>}
    </section>
  )
}
