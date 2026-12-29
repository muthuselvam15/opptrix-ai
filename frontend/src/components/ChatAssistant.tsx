import { FormEvent, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

type Message = {
  id: number
  role: 'user' | 'assistant'
  content: string
}

const QUICK_PROMPTS = [
  'How do I start a research search?',
  'What does a high lead score mean?',
  'How can I improve my outreach?',
]

export default function ChatAssistant() {
  const [open, setOpen] = useState(false)
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 1,
      role: 'assistant',
      content: 'Hi, I’m TRIX AI. Ask me about research, lead scores, or outreach.',
    },
  ])
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, open])

  async function sendMessage(content: string) {
    const trimmed = content.trim()
    if (!trimmed || loading) return

    const userMessage: Message = {
      id: Date.now(),
      role: 'user',
      content: trimmed,
    }
    const nextMessages = [...messages, userMessage]
    setMessages(nextMessages)
    setInput('')
    setLoading(true)

    try {
      const response = await api.chat({
        message: trimmed,
        history: nextMessages.slice(-10).map(({ role, content: text }) => ({
          role,
          content: text,
        })),
      })
      setMessages((current) => [
        ...current,
        {
          id: Date.now() + 1,
          role: 'assistant',
          content: response.message,
        },
      ])
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Unable to reach the AI assistant.'
      setMessages((current) => [
        ...current,
        {
          id: Date.now() + 1,
          role: 'assistant',
          content: `I couldn’t complete that request. ${detail}`,
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void sendMessage(input)
  }

  return (
    <div className="fixed bottom-5 right-5 z-40 sm:bottom-6 sm:right-6">
      {open && (
        <section
          aria-label="TRIX AI assistant"
          className="mb-3 flex h-[min(590px,calc(100vh-120px))] w-[calc(100vw-40px)] max-w-[390px] flex-col overflow-hidden rounded-2xl border border-[#313E17] bg-white shadow-[0_20px_70px_rgba(0,0,0,0.28)]"
        >
          <header className="flex items-center justify-between bg-[#313E17] px-4 py-3 text-white">
            <div className="flex items-center gap-3">
              <img
                src="/trix-robot.svg"
                alt=""
                className="h-11 w-11 rounded-xl border border-white/20"
              />
              <div>
                <p className="font-head text-sm font-semibold">TRIX AI</p>
                <p className="mt-0.5 text-[10px] uppercase tracking-wider text-white/65">Business intelligence chat</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close AI assistant"
              className="rounded-md px-2 py-1 text-xl leading-none text-white/75 hover:bg-white/10 hover:text-white"
            >
              ×
            </button>
          </header>

          <div className="flex-1 space-y-3 overflow-y-auto bg-[#F5F5F5] p-4">
            {messages.map((message) => (
              <div
                key={message.id}
                className={`flex items-end gap-2 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {message.role === 'assistant' && (
                  <img
                    src="/trix-robot.svg"
                    alt=""
                    className="h-7 w-7 shrink-0 rounded-lg"
                  />
                )}
                <div
                  className={`max-w-[88%] rounded-2xl px-3 py-2 text-sm leading-5 ${
                    message.role === 'user'
                      ? 'rounded-br-md bg-[#313E17] text-white'
                      : 'rounded-bl-md border border-[#CCCCCC] bg-white text-[#222222]'
                  }`}
                >
                  {message.content}
                </div>
              </div>
            ))}

            {loading && (
              <div className="w-fit rounded-2xl rounded-bl-md border border-[#CCCCCC] bg-white px-3 py-2 text-xs text-[#555555]">
                Thinking…
              </div>
            )}

            {messages.length === 1 && (
              <div className="space-y-2 pt-1">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="block w-full rounded-lg border border-[#A1BC98] bg-[#EBF2E8] px-3 py-2 text-left text-xs font-semibold text-[#1E3317] hover:bg-[#A1BC98]"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <form onSubmit={handleSubmit} className="border-t border-[#CCCCCC] bg-white p-3">
            <div className="flex gap-2">
              <input
                value={input}
                onChange={(event) => setInput(event.target.value)}
                aria-label="Message TRIX AI"
                placeholder="Ask TRIX AI..."
                className="min-w-0 flex-1 rounded-lg border border-[#999999] px-3 py-2 text-sm text-black placeholder:text-[#777777] focus:border-[#313E17] focus:outline-none"
              />
              <button
                type="submit"
                disabled={!input.trim() || loading}
                className="rounded-lg bg-[#313E17] px-4 text-sm font-semibold text-white hover:bg-[#1E3317] disabled:cursor-not-allowed disabled:opacity-50"
              >
                Send
              </button>
            </div>
          </form>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? 'Close AI assistant' : 'Open AI assistant'}
        aria-expanded={open}
        className="ml-auto flex h-14 items-center gap-2 rounded-full bg-[#313E17] px-5 text-sm font-semibold text-white shadow-[0_10px_35px_rgba(49,62,23,0.35)] transition hover:bg-[#1E3317]"
      >
        <img
          src="/trix-robot.svg"
          alt=""
          className="h-8 w-8 rounded-lg"
        />
        {open ? 'Close' : 'AI Assistant'}
      </button>
    </div>
  )
}
