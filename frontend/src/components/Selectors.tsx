import { CATEGORIES, MODES, type ModeId } from '../data/questions'

interface ModeSelectorProps {
  mode: ModeId
  onChange: (mode: ModeId) => void
}

export function ModeSelector({ mode, onChange }: ModeSelectorProps) {
  return (
    <div
      role="tablist"
      aria-label="Practice mode"
      className="inline-flex rounded-full border border-line bg-surface/60 p-1"
    >
      {MODES.map((m) => {
        const active = mode === m.id
        return (
          <button
            key={m.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(m.id)}
            className={`rounded-full px-4 py-2 text-xs transition-all sm:px-5 sm:text-sm ${
              active
                ? 'bg-ink font-medium text-cream shadow-sm'
                : 'text-ink-soft hover:text-ink'
            }`}
          >
            {m.label}
          </button>
        )
      })}
    </div>
  )
}

interface CategorySelectorProps {
  categoryId: string
  onChange: (id: string) => void
}

export function CategorySelector({ categoryId, onChange }: CategorySelectorProps) {
  return (
    <div className="flex max-w-2xl flex-wrap items-center justify-center gap-x-1 gap-y-1">
      {CATEGORIES.map((c) => {
        const active = categoryId === c.id
        return (
          <button
            key={c.id}
            type="button"
            onClick={() => onChange(c.id)}
            className={`rounded-full px-3.5 py-1.5 text-[13px] transition-colors ${
              active
                ? 'bg-accent-soft font-medium text-accent-deep'
                : 'text-ink-faint hover:text-ink'
            }`}
          >
            {c.label}
          </button>
        )
      })}
    </div>
  )
}

interface DurationSelectorProps {
  duration: number
  onChange: (minutes: number) => void
  min?: number
  max?: number
  label?: string
  ariaLabel?: string
}

export function DurationSelector({
  duration,
  onChange,
  min = 1,
  max = 10,
  label = 'Speak for',
  ariaLabel = 'Speaking duration in minutes',
}: DurationSelectorProps) {
  return (
    <div className="flex w-full max-w-64 flex-col items-center gap-2.5">
      <span className="text-[13px] text-ink-faint">
        {label} <span className="font-semibold text-ink">{duration} min</span>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={1}
        value={duration}
        aria-label={ariaLabel}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full cursor-pointer accent-accent"
      />
      <div className="flex w-full justify-between text-[11px] text-ink-faint">
        <span>{min}</span>
        <span>{max}</span>
      </div>
    </div>
  )
}
