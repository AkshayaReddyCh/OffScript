import { ArrowRight } from 'lucide-react'

interface AboutViewProps {
  onGoHome: () => void
}

const SECTIONS = [
  {
    num: '01',
    title: 'Why we use Offscript',
    body: 'Most people know what they want to say, yet struggle to structure it clearly out loud. Offscript gives you a quiet, distraction-free space to practice thinking and speaking every day — without an audience or pressure.',
  },
  {
    num: '02',
    title: 'Who it’s built for',
    body: 'Designed for students and job seekers preparing for interviews, founders and professionals refining pitches and updates, and anyone building confidence in spontaneous or second-language speaking.',
  },
  {
    num: '03',
    title: 'What makes people use it',
    body: 'Zero friction to start: pick from 8 topic categories, speak Off the Cuff or prepare in Deep Research, and bring your own AI key so your voice and data stay completely private.',
  },
  {
    num: '04',
    title: 'The advantage',
    body: 'See your exact spoken words side by side with a cleaner AI-improved version, backed by objective delivery metrics — speaking pace (WPM), filler rate, and repeated words — plus a heatmap and progress graphs over time.',
  },
] as const

const SKILLS = [
  'Thinking on your feet',
  'Structured explanation',
  'Fewer filler words',
  'Steadier speaking pace',
  'Sharper vocabulary',
] as const

export default function AboutView({ onGoHome }: AboutViewProps) {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col px-6 pb-16 pt-10 sm:px-10 sm:pt-14">
      {/* Editorial Hero */}
      <section className="pb-12 sm:pb-14">
        <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-accent">
          Offscript · Speaking &amp; Thinking Companion
        </p>
        <h1 className="mt-3 max-w-2xl font-serif text-4xl font-semibold leading-[1.12] tracking-tight text-ink sm:text-5xl">
          Make space for your thoughts, then speak them clearly.
        </h1>
        <p className="mt-4 max-w-xl text-base leading-relaxed text-ink-soft">
          A calm, private practice studio that helps you organize ideas under
          time, hear how you actually sound, and improve session by session.
        </p>

        <div className="mt-7">
          <button
            type="button"
            onClick={onGoHome}
            className="inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-accent-deep focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Go to Home page
            <ArrowRight size={16} />
          </button>
        </div>
      </section>

      {/* Clean Editorial Rows — no boxes */}
      <div className="divide-y divide-line border-y border-line">
        {SECTIONS.map((item) => (
          <section
            key={item.num}
            className="grid gap-3 py-7 sm:grid-cols-12 sm:gap-8 sm:py-8"
          >
            <div className="flex items-baseline gap-3 sm:col-span-5">
              <span className="font-mono text-xs text-ink-faint">
                {item.num}
              </span>
              <h2 className="font-serif text-xl text-ink sm:text-2xl">
                {item.title}
              </h2>
            </div>
            <p className="text-sm leading-relaxed text-ink-soft sm:col-span-7">
              {item.body}
            </p>
          </section>
        ))}

        {/* 05 — Skills */}
        <section className="grid gap-3 py-7 sm:grid-cols-12 sm:gap-8 sm:py-8">
          <div className="flex items-baseline gap-3 sm:col-span-5">
            <span className="font-mono text-xs text-ink-faint">05</span>
            <h2 className="font-serif text-xl text-ink sm:text-2xl">
              Skills you’ll gain
            </h2>
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 sm:col-span-7">
            {SKILLS.map((skill) => (
              <span
                key={skill}
                className="inline-flex items-center gap-2 text-sm text-ink-soft"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-accent" />
                {skill}
              </span>
            ))}
          </div>
        </section>
      </div>

      {/* Subtle closing prompt */}
      <section className="mt-10 flex flex-wrap items-center justify-between gap-4">
        <p className="font-serif text-lg text-ink-soft">
          Ready to start your first session?
        </p>
        <button
          type="button"
          onClick={onGoHome}
          className="inline-flex items-center gap-2 rounded-full border border-ink/20 bg-surface/80 px-5 py-2.5 text-xs font-semibold text-ink transition-colors hover:border-ink/40 hover:bg-surface"
        >
          Go to Home page
          <ArrowRight size={14} />
        </button>
      </section>
    </main>
  )
}
