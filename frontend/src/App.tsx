import { lazy, Suspense, useEffect, useState } from 'react'
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'

import Compare from './pages/Compare'
import History from './pages/History'
import Home from './pages/Home'
import LeadDetails from './pages/LeadDetails'
import Leads from './pages/Leads'
import Outreach from './pages/Outreach'
import Research from './pages/Research'
import Login from './pages/Login'
import ChatAssistant from './components/ChatAssistant'
import Landing from './pages/Landing'
import Subscriptions from './pages/Subscriptions'
import { api } from './api/client'

const Analysis = lazy(() => import('./pages/Analysis'))

const NAV = [
  { to: '/outreach', label: 'AI Outreach', symbol: '✉' },
  { to: '/research', label: 'AI Research', symbol: '◎' },
  { to: '/compare', label: 'Company Comparison', symbol: '⇄' },
  { to: '/', label: 'Dashboard', symbol: '▦' },
  { to: '/analysis', label: 'Lead Analysis', symbol: '▥' },
  { to: '/leads', label: 'Lead Discovery', symbol: '◈' },
  { to: '/history', label: 'Search History', symbol: '◷' },
  { to: '/subscriptions', label: 'Subscriptions', symbol: '₹' },
]

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <>
      <div className="px-3 pt-6">
        <nav aria-label="Main navigation" className="space-y-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={onNavigate}
              className={({ isActive }) =>
                [
                  'flex items-center gap-3 rounded-md px-3 py-2.5',
                  'text-sm transition-colors',
                  isActive
                    ? 'bg-olive-action font-semibold text-white'
                    : 'text-white/75 hover:bg-nav-hover hover:text-white',
                ].join(' ')
              }
            >
              <span
                aria-hidden="true"
                className="flex w-5 justify-center text-base"
              >
                {item.symbol}
              </span>
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

    </>
  )
}

export default function App() {
  const location = useLocation()
  const navigate = useNavigate()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [authStatus, setAuthStatus] = useState<'checking' | 'authenticated' | 'anonymous'>('checking')
  const authenticated = authStatus === 'authenticated'

  useEffect(() => {
    let active = true
    api.me()
      .then(() => { if (active) setAuthStatus('authenticated') })
      .catch(() => { if (active) setAuthStatus('anonymous') })
    return () => { active = false }
  }, [])
  const isLandingPage = location.pathname === '/home'
  const hideChatAssistant = isLandingPage || location.pathname === '/subscriptions'

  useEffect(() => {
    setMobileMenuOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!mobileMenuOpen) return

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileMenuOpen(false)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [mobileMenuOpen])

  function handleLogin() {
    setAuthStatus('authenticated')
    navigate('/home')
  }

  async function handleLogout() {
    try {
      await api.logout()
    } finally {
      setAuthStatus('anonymous')
      navigate('/home')
    }
  }

  if (authStatus === 'checking') {
    return (
      <main className="flex min-h-screen items-center justify-center bg-canvas-bg">
        <p className="text-sm text-secondary">Checking your secure session…</p>
      </main>
    )
  }

  if (!authenticated) {
    return <Login onLogin={handleLogin} />
  }

  return (
    <div className="min-h-screen bg-canvas-bg text-black">
      {/* Desktop sidebar */}
      {!isLandingPage && (
        <aside className="fixed inset-y-0 left-0 z-30 hidden w-sidebar flex-col bg-nav-bg md:flex">
          <SidebarContent />
        </aside>
      )}

      {/* Mobile sidebar */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close navigation menu"
            onClick={() => setMobileMenuOpen(false)}
            className="absolute inset-0 bg-black/50"
          />

          <aside className="relative flex h-full w-[250px] flex-col bg-nav-bg shadow-xl">
            <div className="absolute right-3 top-3 z-10">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close menu"
                className="rounded-md px-2 py-1 text-xl text-white hover:bg-nav-hover"
              >
                ×
              </button>
            </div>
            <SidebarContent onNavigate={() => setMobileMenuOpen(false)} />
          </aside>
        </div>
      )}

      {/* Main workspace */}
      <div className={`min-h-screen ${isLandingPage ? '' : 'md:ml-sidebar'}`}>
        {/* Top utility bar */}
        <header
          className={`sticky top-0 z-20 flex h-topbar items-center border-b border-nav-border bg-nav-bg px-4 text-white md:px-6 ${
            isLandingPage ? 'justify-end' : 'justify-between'
          }`}
        >
          {!isLandingPage && (
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                aria-label="Open navigation menu"
                aria-expanded={mobileMenuOpen}
                onClick={() => setMobileMenuOpen(true)}
                className="rounded-md px-2 py-1 text-lg text-white hover:bg-nav-hover md:hidden"
              >
                ☰
              </button>
            </div>
          )}

          {!isLandingPage && (
            <Link
              to="/"
              className="absolute left-1/2 hidden -translate-x-1/2 text-center md:block"
            >
              <p className="font-head text-sm tracking-[0.12em] text-white">
                OPPTRIX <span className="text-[#A1BC98]">AI</span>
              </p>
              <p className="font-mono text-[8px] uppercase tracking-[0.18em] text-white/55">
                Business Intelligence
              </p>
            </Link>
          )}

          <div className="flex shrink-0 items-center gap-2">
            {isLandingPage && (
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-md border border-white/25 px-3 py-1.5 text-xs font-semibold text-white/80 transition-colors hover:border-white/50 hover:text-white"
              >
                Logout
              </button>
            )}
            {!isLandingPage && (
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-md border border-white/25 px-3 py-1.5 text-xs font-semibold text-white/80 transition-colors hover:border-white/50 hover:text-white"
              >
                Logout
              </button>
            )}
            {!isLandingPage && (
              <Link
                to="/research"
                className="rounded-md bg-olive-action px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-olive-hover"
              >
                + Start new research
              </Link>
            )}
          </div>
        </header>

        {/* Existing application routes are preserved */}
        <main
          className={
            isLandingPage
              ? 'min-h-[calc(100vh-48px)] w-full'
              : 'mx-auto w-full max-w-[1600px] px-4 py-5 pb-24 sm:px-5 md:px-6 md:py-6'
          }
        >
          <Suspense
            fallback={
              <div className="flex min-h-40 items-center justify-center">
                <p className="text-sm text-secondary">Loading page...</p>
              </div>
            }
          >
            <Routes>
              <Route path="/home" element={<Landing />} />
              <Route path="/" element={<Home />} />
              <Route path="/research" element={<Research />} />
              <Route path="/research/:searchId" element={<Research />} />
              <Route path="/leads" element={<Leads />} />
              <Route path="/leads/:leadId" element={<LeadDetails />} />
              <Route path="/compare" element={<Compare />} />
              <Route path="/analysis" element={<Analysis />} />
              <Route path="/outreach" element={<Outreach />} />
              <Route path="/history" element={<History />} />
              <Route path="/subscriptions" element={<Subscriptions />} />
              <Route
                path="*"
                element={
                  <div className="rounded-panel border border-border-muted bg-white p-6">
                    <h2 className="font-head text-xl">Page not found</h2>
                    <Link
                      className="mt-3 inline-block text-sm font-semibold text-success underline"
                      to="/"
                    >
                      Return to Dashboard
                    </Link>
                  </div>
                }
              />
            </Routes>
          </Suspense>
        </main>
        {!hideChatAssistant && <ChatAssistant />}
      </div>
    </div>
  )
}
