import { Link } from 'react-router-dom'

export default function Landing() {
  return (
    <main className="min-h-full">
      <section className="relative min-h-[calc(100vh-48px)] overflow-hidden bg-[#A1BC98] px-6 py-12 sm:px-10 sm:py-16 lg:px-14 lg:py-20">
        <div
          aria-hidden="true"
          className="absolute -right-24 -top-24 h-72 w-72 rounded-full border-[48px] border-white/20"
        />
        <div
          aria-hidden="true"
          className="absolute -bottom-32 left-[42%] h-80 w-80 rounded-full bg-[#313E17]/10"
        />

        <div className="relative flex h-full max-w-[1200px] flex-col justify-center">
          <p className="font-mono text-xs font-bold uppercase tracking-[0.28em] text-[#1E3317] sm:text-sm">
            OPPTRIX AI / BUSINESS INTELLIGENCE
          </p>

          <h1 className="mt-5 font-landing text-6xl font-bold leading-[0.88] tracking-[-0.055em] text-black sm:text-7xl lg:text-[8rem] xl:text-[9rem]">
            Opportunity,
            <br />
            made clear.
          </h1>

          <p className="mt-6 max-w-2xl text-base leading-7 text-[#222222] sm:text-lg sm:leading-8">
            Discover promising businesses, understand their potential, and turn
            researched evidence into focused outreach.
          </p>

          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              to="/research"
              className="inline-flex items-center gap-3 rounded-lg bg-[#313E17] px-6 py-4 text-base font-semibold text-white transition hover:bg-[#1E3317]"
            >
              Start new research
              <span aria-hidden="true">→</span>
            </Link>
            <Link
              to="/"
              className="inline-flex items-center rounded-lg border border-[#313E17] px-6 py-4 text-base font-semibold text-[#313E17] transition hover:bg-[#EBF2E8]"
            >
              Dashboard
            </Link>
          </div>
        </div>
      </section>
    </main>
  )
}
