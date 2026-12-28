import { useEffect, useRef, useState } from 'react'
import { BookOpen, Mic, RefreshCw } from 'lucide-react'
import type { ModeId } from '../data/questions'
import { drawInitialTopic, drawTopic, getPool } from '../lib/topics'
import { playLand, playTick } from '../lib/sound'

interface TopicAreaProps {
  mode: ModeId
  categoryId: string
  duration: number
  onStart: (topic: string) => void
}

const SPIN_CYCLES = 17

// Delay per transition: long at the ends, short in the middle,
// producing an accelerate-then-decelerate slot-machine feel.
function spinDelay(step: number): number {
  const t = step / SPIN_CYCLES
  const ramp = Math.sin(Math.PI * t)
  return Math.round(230 - 170 * ramp)
}

function shuffle<T>(arr: T[]): T[] {
  const copy = [...arr]
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy
}

export default function TopicArea({
  mode,
  categoryId,
  duration,
  onStart,
}: TopicAreaProps) {
  const pool = getPool(categoryId, mode)

  const [topic, setTopic] = useState<string>(() =>
    drawInitialTopic(pool, mode, categoryId),
  )
  const [hasSpun, setHasSpun] = useState(false)
  const [spinning, setSpinning] = useState(false)
  const [tick, setTick] = useState(0)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(
    () => () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    },
    [],
  )

  function spin() {
    if (spinning) return

    const final = drawTopic(pool, topic, mode, categoryId)
    const intermediates = shuffle(
      pool.filter((q) => q !== topic && q !== final),
    )

    setSpinning(true)
    let step = 0

    const advance = () => {
      if (step < SPIN_CYCLES && intermediates.length > 0) {
        setTopic(intermediates[step % intermediates.length])
        setTick((t) => t + 1)
        playTick()
        step += 1
        timerRef.current = setTimeout(advance, spinDelay(step))
      } else {
        setTopic(final)
        setTick((t) => t + 1)
        playLand()
        setSpinning(false)
        setHasSpun(true)
      }
    }

    timerRef.current = setTimeout(advance, spinDelay(0))
  }

  const isResearch = mode === 'deep-research'

  return (
    <div className="flex w-full max-w-xl flex-col items-center text-center">
      <div className="flex min-h-[6.5rem] items-center justify-center sm:min-h-[7rem]">
        <p
          key={`${topic}-${tick}`}
          className={`break-words font-serif text-2xl font-medium leading-snug transition-all duration-300 sm:text-4xl ${
            spinning
              ? 'translate-y-1 text-ink-soft/60 opacity-40 blur-[1px]'
              : hasSpun
                ? 'text-ink opacity-100'
                : 'text-ink-soft opacity-100'
          }`}
        >
          “{topic}”
        </p>
      </div>

      <div className="mt-6 flex w-full flex-col items-center gap-3.5 sm:w-auto sm:flex-row sm:gap-4">
        <button
          type="button"
          onClick={spin}
          disabled={spinning}
          className="group inline-flex w-full items-center justify-center gap-3 rounded-full bg-accent px-9 py-3.5 text-base font-semibold text-white shadow-md transition-all hover:bg-accent-deep active:scale-[0.98] disabled:cursor-wait disabled:opacity-80 sm:w-auto"
        >
          <RefreshCw
            size={18}
            strokeWidth={2.25}
            className={
              spinning
                ? 'animate-spin'
                : 'transition-transform group-hover:rotate-180'
            }
          />
          {spinning ? 'Spinning…' : 'Spin'}
        </button>

        <button
          type="button"
          onClick={() => onStart(topic)}
          disabled={spinning}
          className="inline-flex w-full items-center justify-center gap-2.5 rounded-full border border-ink/15 bg-surface/70 px-7 py-3.5 text-base font-semibold text-ink transition-all hover:border-ink/30 hover:bg-surface active:scale-[0.98] disabled:cursor-wait disabled:opacity-50 sm:w-auto"
        >
          {isResearch ? (
            <BookOpen size={18} strokeWidth={2} />
          ) : (
            <Mic size={18} strokeWidth={2} />
          )}
          {isResearch
            ? `Start research · ${duration} min`
            : `Start speaking · ${duration} min`}
        </button>
      </div>
    </div>
  )
}
