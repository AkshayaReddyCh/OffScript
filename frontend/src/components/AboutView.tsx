import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowRight } from 'lucide-react'

interface AboutViewProps {
  onGoHome: () => void
}

const CATEGORIES = [
  'General',
  'Technology',
  'Psychology',
  'Entrepreneurship',
  'Society',
  'Personal Finance',
  'History',
  'Creativity',
] as const

const STEPS = [
  {
    num: '01',
    title: 'Spin a topic',
    detail: `8 categories: ${CATEGORIES.join(', ')}`,
  },
  {
    num: '02',
    title: 'Pick your time',
    detail: 'Set a calm timer before you begin.',
  },
  {
    num: '03',
    title: 'Speak',
    detail: 'Talk through the idea out loud.',
  },
  {
    num: '04',
    title: 'Reflect',
    detail: 'Review what you said and how it lands.',
  },
] as const

const PRINCIPLES = [
  "You don't need perfect words to begin.",
  'Your real speech is where you start.',
  'Small, regular practice adds up.',
] as const

function FadeInSection({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  const ref = useRef<HTMLDivElement | null>(null)
  const [visible, setVisible] = useState(() => {
    if (typeof window === 'undefined') return true
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  })

  useEffect(() => {
    if (visible) return
    const node = ref.current
    if (!node || typeof IntersectionObserver === 'undefined') {
      setVisible(true)
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { threshold: 0.12, rootMargin: '0px 0px -24px 0px' },
    )

    observer.observe(node)
    return () => observer.disconnect()
  }, [visible])

  return (
    <div
      ref={ref}
      className={`transition-all duration-700 ease-out motion-reduce:transition-none ${
        visible
          ? 'translate-y-0 opacity-100'
          : 'translate-y-3 opacity-0 motion-reduce:translate-y-0 motion-reduce:opacity-100'
      } ${className}`}
    >
      {children}
    </div>
  )
}

function FillerChip({ children }: { children: string }) {
  return (
    <span className="rounded bg-accent-soft px-1 py-0.5 text-ink underline decoration-accent/50 decoration-1 underline-offset-2">
      {children}
    </span>
  )
}

export default function AboutView({ onGoHome }: AboutViewProps) {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col px-5 pb-20 pt-8 sm:px-10 sm:pt-14">
      {/* 1. Hero */}
      <section className="pb-14 sm:pb-16">
        <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-ink-soft">
          OFFSCRIPT · SPEAKING &amp; THINKING COMPANION
        </p>
        <h1 className="mt-4 max-w-2xl font-serif text-3xl font-semibold leading-[1.14] tracking-tight text-ink sm:text-5xl">
          Make space for your thoughts, then speak them clearly.
        </h1>
        <p className="mt-5 max-w-xl text-base leading-relaxed text-ink-soft">
          A calm place to practise putting ideas into words, one session at a
          time.
        </p>

        <div className="mt-8">
          <button
            type="button"
            onClick={onGoHome}
            className="inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-accent-deep focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Start speaking
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
      </section>

      <div className="divide-y divide-line border-t border-line">
        {/* 2. Problem / Room to practise */}
        <FadeInSection>
          <section className="grid gap-4 py-12 sm:grid-cols-12 sm:gap-8 sm:py-14">
            <h2 className="font-serif text-2xl leading-snug text-ink sm:col-span-5">
              Knowing it isn&apos;t the same as saying it.
            </h2>
            <p className="text-base leading-relaxed text-ink-soft sm:col-span-7">
              You have the idea. Then you start talking, and the words scatter.
              Offscript gives you room to practise, without an audience.
            </p>
          </section>
        </FadeInSection>

        {/* 3. How a session works */}
        <FadeInSection>
          <section className="py-12 sm:py-14">
            <h2 className="font-serif text-2xl text-ink">
              How a session works
            </h2>
            <ol className="mt-7 grid gap-6 md:grid-cols-4 md:gap-5">
              {STEPS.map((step, index) => (
                <li
                  key={step.num}
                  className="relative flex flex-col gap-2 border-l border-line pl-4 md:border-l-0 md:border-t md:pl-0 md:pt-4"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-ink-faint">
                      {step.num}
                    </span>
                    {index < STEPS.length - 1 && (
                      <span
                        aria-hidden="true"
                        className="hidden text-xs text-ink-faint md:inline"
                      >
                        →
                      </span>
                    )}
                  </div>
                  <h3 className="font-serif text-lg text-ink">{step.title}</h3>
                  <p className="text-sm leading-relaxed text-ink-soft">
                    {step.detail}
                  </p>
                </li>
              ))}
            </ol>
          </section>
        </FadeInSection>

        {/* 4. Visual centre — Example comparison */}
        <FadeInSection>
          <section className="py-14 sm:py-16">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-serif text-2xl text-ink sm:text-3xl">
                Your idea, said more clearly.
              </h2>
              <span className="text-xs font-medium uppercase tracking-[0.18em] text-ink-faint">
                Example
              </span>
            </div>

            <div className="mt-7 grid gap-4 sm:grid-cols-2 sm:gap-6">
              <article className="rounded-2xl border border-line bg-surface p-6">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-soft">
                    You said
                  </h3>
                  <span className="text-[11px] font-medium text-ink-faint">
                    Example
                  </span>
                </div>
                <p className="mt-4 text-base leading-relaxed text-ink">
                  &ldquo;So, <FillerChip>um</FillerChip>, I think technology is{' '}
                  <FillerChip>like</FillerChip>, it&apos;s good, but we,{' '}
                  <FillerChip>you know</FillerChip>, we depend on it too much,{' '}
                  <FillerChip>like</FillerChip> for everything.&rdquo;
                </p>
              </article>

              <article className="rounded-2xl border border-line bg-surface p-6">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-accent-deep dark:text-accent">
                    Clearer
                  </h3>
                  <span className="text-[11px] font-medium text-ink-faint">
                    Example
                  </span>
                </div>
                <p className="mt-4 text-base leading-relaxed text-ink">
                  &ldquo;I think technology is good, but we depend on it too
                  much, for everything.&rdquo;
                </p>
              </article>
            </div>

            <p className="mt-5 text-sm leading-relaxed text-ink-soft">
              Speaking pace, filler rate and repeated words are tracked, with
              progress over time.
            </p>
          </section>
        </FadeInSection>

        {/* 5. Two ways to practise */}
        <FadeInSection>
          <section className="py-12 sm:py-14">
            <h2 className="font-serif text-2xl text-ink">
              Two ways to practise
            </h2>
            <div className="mt-7 grid gap-8 sm:grid-cols-2 sm:gap-10">
              <div className="border-t border-line pt-5">
                <h3 className="font-serif text-xl text-ink">Off the Cuff</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-soft">
                  Get a topic and start speaking.
                </p>
              </div>
              <div className="border-t border-line pt-5">
                <h3 className="font-serif text-xl text-ink">Deep Research</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-soft">
                  Take time to prepare, then speak.
                </p>
              </div>
            </div>
          </section>
        </FadeInSection>

        {/* 6. Large, quiet typography */}
        <FadeInSection>
          <section className="py-14 sm:py-16">
            <h2 className="max-w-2xl font-serif text-2xl font-normal leading-snug tracking-tight text-ink sm:text-4xl">
              Think freely. Speak naturally. Improve intentionally.
            </h2>
            <ul className="mt-6 space-y-2 text-sm leading-relaxed text-ink-soft sm:text-base">
              {PRINCIPLES.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
        </FadeInSection>

        {/* 7. Audience */}
        <FadeInSection>
          <section className="grid gap-4 py-12 sm:grid-cols-12 sm:gap-8 sm:py-14">
            <h2 className="font-serif text-2xl leading-snug text-ink sm:col-span-5">
              For anyone with something to say
            </h2>
            <p className="text-base leading-relaxed text-ink-soft sm:col-span-7">
              Students, job seekers, professionals, second-language speakers, and
              fluent speakers who want to think and speak more sharply.
            </p>
          </section>
        </FadeInSection>

        {/* 8. Privacy & Closing */}
        <FadeInSection>
          <section className="py-12 sm:py-14">
            <p className="max-w-2xl text-xs leading-relaxed text-ink-soft">
              When you transcribe a session, your audio is sent through our
              server in memory to your chosen AI provider and is not saved on
              our servers, while your transcripts, notes, and speech metrics are
              stored in your account&apos;s database.
            </p>

            <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-8">
              <p className="font-serif text-xl text-ink">
                Your first topic is one spin away.
              </p>
              <button
                type="button"
                onClick={onGoHome}
                className="inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-accent-deep focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                Start speaking
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            </div>
          </section>
        </FadeInSection>
      </div>
    </main>
  )
}
