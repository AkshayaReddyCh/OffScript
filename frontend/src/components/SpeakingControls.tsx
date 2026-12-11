import { Mic, MicOff } from 'lucide-react'
import type { MicStatus } from '../lib/persistence'
import { formatTime } from '../lib/time'

interface CountdownRingProps {
  secondsLeft: number
  totalSeconds: number
  finished?: boolean
  sizeClassName?: string
}

export function CountdownRing({
  secondsLeft,
  totalSeconds,
  finished = false,
  sizeClassName = 'h-56 w-56 sm:h-64 sm:w-64',
}: CountdownRingProps) {
  const progress = totalSeconds > 0 ? secondsLeft / totalSeconds : 0
  const radius = 84
  const circumference = 2 * Math.PI * radius
  const lowTime = secondsLeft <= 30 && !finished

  return (
    <div className={`relative ${sizeClassName}`}>
      <svg
        viewBox="0 0 200 200"
        className="h-full w-full -rotate-90"
        aria-hidden="true"
      >
        <circle
          cx="100"
          cy="100"
          r={radius}
          fill="none"
          stroke="var(--color-line)"
          strokeWidth="6"
        />
        <circle
          cx="100"
          cy="100"
          r={radius}
          fill="none"
          stroke={lowTime ? 'var(--color-accent)' : 'var(--color-ink)'}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - progress)}
          className="transition-[stroke-dashoffset] duration-300 ease-linear"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span
          className={`font-serif text-5xl tabular-nums tracking-tight sm:text-6xl ${
            lowTime ? 'text-accent' : 'text-ink'
          }`}
        >
          {formatTime(secondsLeft)}
        </span>
        <span className="mt-1 text-[11px] uppercase tracking-[0.18em] text-ink-faint">
          remaining
        </span>
      </div>
    </div>
  )
}

interface MicStatusTextProps {
  micStatus: MicStatus
}

export function MicStatusText({ micStatus }: MicStatusTextProps) {
  return (
    <p className="inline-flex items-center gap-2 text-center text-[13px] text-ink-soft">
      {micStatus === 'recording' && (
        <>
          <Mic size={14} className="shrink-0 text-accent" />
          Recording
        </>
      )}
      {micStatus === 'pending' && (
        <>
          <Mic size={14} className="shrink-0 animate-pulse text-ink-faint" />
          Requesting microphone…
        </>
      )}
      {micStatus === 'denied' && (
        <>
          <MicOff size={14} className="shrink-0 text-ink-faint" />
          Microphone unavailable — session continues without recording
        </>
      )}
      {micStatus === 'unsupported' && (
        <>
          <MicOff size={14} className="shrink-0 text-ink-faint" />
          Recording not supported in this browser
        </>
      )}
    </p>
  )
}
