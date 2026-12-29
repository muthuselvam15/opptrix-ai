import { FormEvent, useState } from 'react'
import { ApiError, api } from '../api/client'

type LoginProps = {
  onLogin: () => void
}

type Mode = 'login' | 'register'

export default function Login({ onLogin }: LoginProps) {
  const [mode, setMode] = useState<Mode>('login')
  const [credential, setCredential] = useState(
    () => localStorage.getItem('opptrix_saved_credential') ?? '',
  )
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(
    () => Boolean(localStorage.getItem('opptrix_saved_credential')),
  )
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (mode === 'register') {
      if (!username.trim() || !email.trim() || !password) {
        setError('Enter a username, email address, and password.')
        return
      }
      if (password.length < 8) {
        setError('Use a password with at least 8 characters.')
        return
      }
    } else if (!credential.trim() || !password) {
      setError('Enter your username or email and password.')
      return
    }

    setLoading(true)
    try {
      if (mode === 'register') {
        await api.register({ username: username.trim(), email: email.trim(), password })
        await api.login({ credential: username.trim(), password })
        if (remember) localStorage.setItem('opptrix_saved_credential', username.trim())
        else localStorage.removeItem('opptrix_saved_credential')
      } else {
        await api.login({ credential: credential.trim(), password })
        if (remember) localStorage.setItem('opptrix_saved_credential', credential.trim())
        else localStorage.removeItem('opptrix_saved_credential')
      }
      onLogin()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to authenticate. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <div className="login-grid" aria-hidden="true" />
      <div className="login-glow login-glow-one" aria-hidden="true" />
      <div className="login-glow login-glow-two" aria-hidden="true" />

      <header className="relative z-10 flex items-center justify-between px-5 py-5 sm:px-8 lg:px-12">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-full border border-white/30 text-sm font-semibold text-white">O</span>
          <div>
            <p className="font-head text-sm tracking-[0.18em] text-white">OPPTRIX <span className="text-[#A1BC98]">AI</span></p>
            <p className="font-mono text-[9px] uppercase tracking-[0.22em] text-white/55">Business Intelligence</p>
          </div>
        </div>
      </header>

      <div className="relative z-10 mx-auto grid min-h-[calc(100vh-78px)] w-full max-w-[1440px] items-center gap-12 px-5 pb-10 sm:px-8 lg:grid-cols-[1fr_440px] lg:px-12 lg:pb-16">
        <section className="max-w-4xl py-8 lg:py-0">
          <p className="mb-5 font-mono text-[10px] uppercase tracking-[0.28em] text-[#A1BC98] sm:text-xs">
            Intelligence / Discovery / Growth
          </p>
          <h1 className="login-title">Find the opportunity.<span>Move with confidence.</span></h1>
          <p className="mt-6 max-w-xl text-sm leading-6 text-white/70 sm:text-base">
            Sign in to uncover promising leads, compare companies, and turn researched data into focused outreach.
          </p>
        </section>

        <section className="login-card" aria-labelledby="login-heading">
          <div className="mb-6">
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-[#313E17]">Private workspace</p>
            <h2 id="login-heading" className="mt-2 font-head text-3xl text-black">
              {mode === 'login' ? 'Welcome back' : 'Create your account'}
            </h2>
            <p className="mt-2 text-sm leading-5 text-black/60">
              {mode === 'login' ? 'Enter your credentials to continue to OPPTRIX AI.' : 'Register to create your secure OPPTRIX AI workspace.'}
            </p>
          </div>

          <div className="mb-6 grid grid-cols-2 rounded-lg bg-black/5 p-1">
            <button type="button" onClick={() => { setMode('login'); setError('') }} className={`rounded-md px-3 py-2 text-sm font-semibold ${mode === 'login' ? 'bg-white text-[#313E17] shadow-sm' : 'text-black/60'}`}>
              Sign in
            </button>
            <button type="button" onClick={() => { setMode('register'); setError('') }} className={`rounded-md px-3 py-2 text-sm font-semibold ${mode === 'register' ? 'bg-white text-[#313E17] shadow-sm' : 'text-black/60'}`}>
              Register
            </button>
          </div>

          <form onSubmit={handleSubmit} noValidate>
            <div className="space-y-5">
              {mode === 'register' ? (
                <>
                  <div>
                    <label htmlFor="username" className="label text-black/70">Username</label>
                    <input id="username" name="username" type="text" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} className="login-input" placeholder="Choose a username" />
                  </div>
                  <div>
                    <label htmlFor="email" className="label text-black/70">Email address</label>
                    <input id="email" name="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} className="login-input" placeholder="you@company.com" />
                  </div>
                </>
              ) : (
                <div>
                  <label htmlFor="credential" className="label text-black/70">Username or email</label>
                  <input id="credential" name="credential" type="text" autoComplete="username" value={credential} onChange={(event) => setCredential(event.target.value)} className="login-input" placeholder="you@company.com" />
                </div>
              )}

              <div>
                <div className="mb-1 flex items-center justify-between">
                  <label htmlFor="password" className="label mb-0 text-black/70">Password</label>
                  <button type="button" onClick={() => setShowPassword((visible) => !visible)} className="text-xs font-semibold text-[#313E17] hover:underline" aria-label={showPassword ? 'Hide password' : 'Show password'}>
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                <input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} className="login-input" placeholder="Enter your password" />
              </div>

              {mode === 'login' && (
                <label className="flex cursor-pointer items-center gap-2 text-sm text-black/65">
                  <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} className="h-4 w-4 accent-[#313E17]" />
                  Remember my username
                </label>
              )}
            </div>

            {error && <p role="alert" className="mt-4 rounded-compact bg-[#BA1A1A]/10 px-3 py-2 text-sm text-[#BA1A1A]">{error}</p>}

            <button type="submit" disabled={loading} className="login-submit disabled:cursor-not-allowed disabled:opacity-60">
              {loading ? 'Please wait…' : mode === 'login' ? 'Enter workspace' : 'Create account'}
              <span aria-hidden="true">→</span>
            </button>
          </form>
        </section>
      </div>
    </main>
  )
}
