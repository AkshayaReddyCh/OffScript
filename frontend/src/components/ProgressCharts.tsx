import { useMemo, useState } from 'react'
import type { HeatmapDay, SessionMetricPoint } from '../lib/api'

const MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
]

function formatDurationShort(seconds: number): string {
  if (seconds < 60) return `${seconds}s`
  const mins = Math.floor(seconds / 60)
  const secs = seconds % 60
  return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`
}

function formatFullUtcDate(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  if (!y || !m || !d) return isoDate
  return new Intl.DateTimeFormat('en-US', {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(y, m - 1, d)))
}

function formatShortUtcDate(isoTs: string): string {
  const dt = new Date(isoTs)
  if (Number.isNaN(dt.getTime())) return isoTs.slice(0, 10)
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

interface CalendarHeatmapProps {
  days: HeatmapDay[]
}

export function CalendarHeatmap({ days }: CalendarHeatmapProps) {
  const [currentYear] = useState(() => new Date().getUTCFullYear())

  const availableYears = useMemo(() => {
    const years = new Set<number>([currentYear])
    for (const d of days) {
      const y = Number(d.date.slice(0, 4))
      if (!Number.isNaN(y)) years.add(y)
    }
    return Array.from(years).sort((a, b) => b - a)
  }, [currentYear, days])

  const [selectedYear, setSelectedYear] = useState<number>(currentYear)
  const [activeCell, setActiveCell] = useState<{
    date: string
    count: number
    durationSeconds: number
  } | null>(null)

  const dayMap = useMemo(() => {
    const map = new Map<string, HeatmapDay>()
    for (const d of days) {
      map.set(d.date, d)
    }
    return map
  }, [days])

  const { weeks, monthLabels } = useMemo(() => {
    const jan1 = new Date(Date.UTC(selectedYear, 0, 1))
    const dec31 = new Date(Date.UTC(selectedYear, 11, 31))
    const startOffset = jan1.getUTCDay()
    const gridStart = new Date(jan1)
    gridStart.setUTCDate(jan1.getUTCDate() - startOffset)

    const builtWeeks: Array<
      Array<{ date: string; inYear: boolean; data?: HeatmapDay }>
    > = []
    const labels: Array<{ weekIndex: number; label: string }> = []
    let lastMonth = -1

    const cursor = new Date(gridStart)
    let weekIdx = 0
    while (cursor <= dec31 || cursor.getUTCDay() !== 0) {
      const week: Array<{ date: string; inYear: boolean; data?: HeatmapDay }> =
        []
      for (let d = 0; d < 7; d++) {
        const iso = cursor.toISOString().slice(0, 10)
        const inYear = cursor.getUTCFullYear() === selectedYear
        if (inYear && cursor.getUTCDate() === 1) {
          const m = cursor.getUTCMonth()
          if (m !== lastMonth) {
            labels.push({ weekIndex: weekIdx, label: MONTHS[m] })
            lastMonth = m
          }
        }
        week.push({
          date: iso,
          inYear,
          data: inYear ? dayMap.get(iso) : undefined,
        })
        cursor.setUTCDate(cursor.getUTCDate() + 1)
      }
      builtWeeks.push(week)
      weekIdx += 1
      if (cursor > dec31 && cursor.getUTCDay() === 0) break
    }
    return { weeks: builtWeeks, monthLabels: labels }
  }, [dayMap, selectedYear])

  function cellColor(count: number | undefined, inYear: boolean): string {
    if (!inYear) return 'fill-transparent'
    if (!count || count === 0) return 'fill-line/70'
    if (count === 1) return 'fill-accent/40'
    if (count === 2) return 'fill-accent/70'
    return 'fill-accent'
  }

  return (
    <section className="rounded-2xl border border-line bg-surface/80 p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xs font-medium uppercase tracking-[0.16em] text-ink-faint">
            Speaking calendar
          </h2>
          <p className="mt-0.5 text-xs text-ink-soft">
            Completed speaking sessions by day (research time excluded)
          </p>
        </div>

        <select
          value={selectedYear}
          onChange={(e) => {
            setSelectedYear(Number(e.target.value))
            setActiveCell(null)
          }}
          aria-label="Heatmap year"
          className="rounded-full border border-line bg-cream px-3 py-1 text-xs font-medium text-ink focus:outline-none"
        >
          {availableYears.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      <div
        className="mb-2 min-h-[1.5rem] text-xs text-ink-soft"
        aria-live="polite"
      >
        {activeCell ? (
          <span className="inline-flex flex-wrap items-center gap-1.5 rounded-lg border border-line bg-cream/80 px-2.5 py-1">
            <span className="font-medium text-ink">
              {formatFullUtcDate(activeCell.date)}
            </span>
            <span>·</span>
            <span>
              {activeCell.count} speaking{' '}
              {activeCell.count === 1 ? 'session' : 'sessions'}
            </span>
            {activeCell.durationSeconds > 0 && (
              <span className="text-ink-faint">
                ({formatDurationShort(activeCell.durationSeconds)})
              </span>
            )}
          </span>
        ) : (
          <span className="text-ink-faint">
            Hover or tap any day to inspect speaking activity.
          </span>
        )}
      </div>

      <div
        className="overflow-x-auto pb-1"
        onMouseLeave={() => setActiveCell(null)}
      >
        <svg
          viewBox={`0 0 ${weeks.length * 14 + 2} 118`}
          className="h-auto min-w-[660px] w-full"
          role="img"
          aria-label={`Speaking activity heatmap for ${selectedYear}`}
        >
          {monthLabels.map((m) => (
            <text
              key={`${m.label}-${m.weekIndex}`}
              x={m.weekIndex * 14 + 2}
              y={11}
              className="fill-ink-faint text-[9px]"
            >
              {m.label}
            </text>
          ))}

          {weeks.map((week, wIdx) =>
            week.map((cell, dIdx) => {
              const count = cell.data?.count ?? 0
              const durationSeconds = cell.data?.duration_seconds ?? 0
              const isSelected = activeCell?.date === cell.date
              return (
                <rect
                  key={cell.date}
                  x={wIdx * 14 + 2}
                  y={20 + dIdx * 13}
                  width={10}
                  height={10}
                  rx={2}
                  tabIndex={cell.inYear ? 0 : -1}
                  className={`${cellColor(cell.data?.count, cell.inYear)} ${
                    cell.inYear ? 'cursor-pointer outline-none' : ''
                  } ${isSelected ? 'stroke-ink stroke-[1.25]' : ''}`}
                  onMouseEnter={() => {
                    if (cell.inYear) {
                      setActiveCell({
                        date: cell.date,
                        count,
                        durationSeconds,
                      })
                    }
                  }}
                  onFocus={() => {
                    if (cell.inYear) {
                      setActiveCell({
                        date: cell.date,
                        count,
                        durationSeconds,
                      })
                    }
                  }}
                  onClick={() => {
                    if (cell.inYear) {
                      setActiveCell({
                        date: cell.date,
                        count,
                        durationSeconds,
                      })
                    }
                  }}
                >
                  {cell.inYear && (
                    <title>
                      {formatFullUtcDate(cell.date)} — {count} speaking{' '}
                      {count === 1 ? 'session' : 'sessions'}
                    </title>
                  )}
                </rect>
              )
            }),
          )}
        </svg>
      </div>
    </section>
  )
}

interface MetricChartPoint {
  dateLabel: string
  topic: string
  value: number
}

interface MetricChartProps {
  title: string
  description: string
  unit: string
  points: MetricChartPoint[]
  emptyText: string
}

function formatMetricVal(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1)
}

function MetricLineChart({
  title,
  description,
  unit,
  points,
  emptyText,
}: MetricChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null)

  if (points.length === 0) {
    return (
      <div className="flex flex-col justify-between rounded-2xl border border-line bg-surface/75 p-4">
        <div>
          <p className="text-sm font-medium text-ink">{title}</p>
          <p className="mt-1 text-xs leading-relaxed text-ink-soft">
            {description}
          </p>
        </div>
        <p className="mt-6 text-xs italic text-ink-faint">{emptyText}</p>
      </div>
    )
  }

  const width = 300
  const height = 148
  const padLeft = 36
  const padRight = 14
  const padTop = 16
  const padBottom = 26

  const values = points.map((p) => p.value)
  const rawMin = Math.min(...values)
  const rawMax = Math.max(...values)
  const minVal = rawMin === rawMax ? Math.max(0, rawMin - 1) : rawMin
  const maxVal = rawMin === rawMax ? rawMax + 1 : rawMax
  const midVal = (minVal + maxVal) / 2
  const span = maxVal - minVal || 1

  const coords = points.map((p, idx) => {
    const x =
      points.length === 1
        ? (padLeft + width - padRight) / 2
        : padLeft + (idx / (points.length - 1)) * (width - padLeft - padRight)
    const y =
      height -
      padBottom -
      ((p.value - minVal) / span) * (height - padTop - padBottom)
    return { x, y, ...p }
  })

  const polyline = coords.map((c) => `${c.x},${c.y}`).join(' ')
  const latest = points[points.length - 1]
  const activePoint = hoveredIdx !== null ? coords[hoveredIdx] : null

  return (
    <div
      className="flex flex-col justify-between rounded-2xl border border-line bg-surface/75 p-4"
      onMouseLeave={() => setHoveredIdx(null)}
    >
      <div>
        <div className="flex items-baseline justify-between gap-2">
          <p className="text-sm font-medium text-ink">{title}</p>
          <span className="shrink-0 font-serif text-xl text-ink">
            {formatMetricVal(latest.value)}
            {unit ? (
              <span className="ml-1 text-xs font-sans text-ink-soft">
                {unit}
              </span>
            ) : null}
          </span>
        </div>
        <p className="mt-1 text-xs leading-relaxed text-ink-soft">
          {description}
        </p>
      </div>

      <div className="mt-2 min-h-[1.25rem] text-[11px] text-ink-soft">
        {activePoint ? (
          <span className="inline-flex flex-wrap items-center gap-1 rounded-md border border-line bg-cream px-2 py-0.5">
            <span className="font-medium text-ink">
              {activePoint.dateLabel}
            </span>
            <span>·</span>
            <span className="max-w-[10rem] truncate">{activePoint.topic}</span>
            <span>·</span>
            <span className="font-semibold text-accent-deep">
              {formatMetricVal(activePoint.value)}
              {unit ? ` ${unit}` : ''}
            </span>
          </span>
        ) : (
          <span className="text-ink-faint">
            Latest session · {latest.dateLabel}
          </span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="mt-1 h-36 w-full overflow-visible"
        role="img"
        aria-label={title}
      >
        {/* Horizontal gridlines + Y-axis labels */}
        {[
          { val: maxVal, y: padTop },
          { val: midVal, y: (padTop + height - padBottom) / 2 },
          { val: minVal, y: height - padBottom },
        ].map((tick, idx) => (
          <g key={idx}>
            <line
              x1={padLeft}
              y1={tick.y}
              x2={width - padRight}
              y2={tick.y}
              className="stroke-line"
              strokeWidth={1}
              strokeDasharray={idx < 2 ? '2 2' : undefined}
            />
            <text
              x={padLeft - 6}
              y={tick.y + 3}
              textAnchor="end"
              className="fill-ink-faint text-[9px]"
            >
              {formatMetricVal(tick.val)}
            </text>
          </g>
        ))}

        {coords.length > 1 && (
          <polyline
            fill="none"
            points={polyline}
            className="stroke-accent"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}

        {coords.map((c, idx) => {
          const isHovered = hoveredIdx === idx
          return (
            <g key={idx}>
              <circle
                cx={c.x}
                cy={c.y}
                r={isHovered ? 5.5 : 3.5}
                className="cursor-pointer fill-accent transition-all"
                onMouseEnter={() => setHoveredIdx(idx)}
                onClick={() => setHoveredIdx(idx)}
              >
                <title>
                  {c.dateLabel} ({c.topic}): {formatMetricVal(c.value)}
                  {unit ? ` ${unit}` : ''}
                </title>
              </circle>
            </g>
          )
        })}

        {/* X-axis first & last date labels */}
        <text
          x={coords[0].x}
          y={height - 6}
          textAnchor={coords.length === 1 ? 'middle' : 'start'}
          className="fill-ink-faint text-[9px]"
        >
          {coords[0].dateLabel}
        </text>
        {coords.length > 1 && (
          <text
            x={coords[coords.length - 1].x}
            y={height - 6}
            textAnchor="end"
            className="fill-ink-faint text-[9px]"
          >
            {coords[coords.length - 1].dateLabel}
          </text>
        )}
      </svg>
    </div>
  )
}

interface PerformanceGraphsProps {
  metrics: SessionMetricPoint[]
}

export function PerformanceGraphs({ metrics }: PerformanceGraphsProps) {
  const nonFillerPoints = metrics.map((m) => ({
    dateLabel: formatShortUtcDate(m.started_at),
    topic: m.topic,
    value: m.non_filler_words,
  }))

  const fillerFreqPoints = metrics
    .filter((m) => m.filler_frequency !== null)
    .map((m) => ({
      dateLabel: formatShortUtcDate(m.started_at),
      topic: m.topic,
      value: m.filler_frequency as number,
    }))

  const ratePoints = metrics
    .filter((m) => m.speaking_rate_wpm !== null)
    .map((m) => ({
      dateLabel: formatShortUtcDate(m.started_at),
      topic: m.topic,
      value: m.speaking_rate_wpm as number,
    }))

  return (
    <section className="space-y-3">
      <h2 className="text-xs font-medium uppercase tracking-[0.16em] text-ink-faint">
        Performance graphs
      </h2>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <MetricLineChart
          title="Non-filler words"
          description="Number of meaningful words spoken in each session, excluding identified filler words."
          unit="words"
          points={nonFillerPoints}
          emptyText="Analyze a completed speaking session to plot non-filler words."
        />
        <MetricLineChart
          title="Filler frequency"
          description="Number of filler words used for every 100 spoken words. Lower values indicate fewer fillers."
          unit="/ 100w"
          points={fillerFreqPoints}
          emptyText="Analyze a completed speaking session to plot filler rate."
        />
        <MetricLineChart
          title="Speaking rate"
          description="Number of words spoken per minute."
          unit="wpm"
          points={ratePoints}
          emptyText="Analyze a completed speaking session to plot speaking rate."
        />
      </div>
    </section>
  )
}
