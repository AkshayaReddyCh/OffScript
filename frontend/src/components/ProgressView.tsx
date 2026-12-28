import { useEffect, useState } from 'react'
import { ArrowLeft, ChevronDown, ChevronUp, Trash2 } from 'lucide-react'
import {
  apiClient,
  type BackendResearchSession,
  type BackendSpeakingSession,
  type ProgressSummary,
} from '../lib/api'
import { CalendarHeatmap, PerformanceGraphs } from './ProgressCharts'
import SessionReviewPanel from './SessionReviewPanel'

interface ProgressViewProps {
  isAuthenticated: boolean
  onBack: () => void
  onRequestAuth: () => void
}

function formatTotalDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`
  const mins = Math.floor(seconds / 60)
  const hrs = Math.floor(mins / 60)
  const remMins = mins % 60
  if (hrs > 0) return `${hrs}h ${remMins}m`
  return `${mins}m`
}

export default function ProgressView({
  isAuthenticated,
  onBack,
  onRequestAuth,
}: ProgressViewProps) {
  const [summary, setSummary] = useState<ProgressSummary | null>(null)
  const [speakingSessions, setSpeakingSessions] = useState<
    BackendSpeakingSession[]
  >([])
  const [researchSessions, setResearchSessions] = useState<
    BackendResearchSession[]
  >([])
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [expandedResearchId, setExpandedResearchId] = useState<string | null>(
    null,
  )
  const [researchNotesById, setResearchNotesById] = useState<
    Record<string, { content: string; error?: string; loading?: boolean }>
  >({})
  const [loading, setLoading] = useState(isAuthenticated)
  const [error, setError] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<{
    kind: 'speaking' | 'research'
    id: string
    topic: string
  } | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  async function confirmDeleteSession() {
    if (!deleteTarget) return
    setDeleting(true)
    setDeleteError(null)
    try {
      if (deleteTarget.kind === 'speaking') {
        await apiClient.deleteSpeakingSession(deleteTarget.id)
        setSpeakingSessions((prev) =>
          prev.filter((item) => item.id !== deleteTarget.id),
        )
        if (expandedId === deleteTarget.id) setExpandedId(null)
        const refreshedSummary = await apiClient.getProgressSummary()
        setSummary(refreshedSummary)
      } else {
        await apiClient.deleteResearchSession(deleteTarget.id)
        setResearchSessions((prev) =>
          prev.filter((item) => item.id !== deleteTarget.id),
        )
        if (expandedResearchId === deleteTarget.id) setExpandedResearchId(null)
        const [refreshedSummary, refreshedSpeaking] = await Promise.all([
          apiClient.getProgressSummary(),
          apiClient.listSpeakingSessions(50, 0),
        ])
        setSummary(refreshedSummary)
        setSpeakingSessions(refreshedSpeaking.items)
      }
      setDeleteTarget(null)
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : 'Unable to delete session.',
      )
    } finally {
      setDeleting(false)
    }
  }

  async function handleToggleResearch(researchId: string) {
    if (expandedResearchId === researchId) {
      setExpandedResearchId(null)
      return
    }
    setExpandedResearchId(researchId)
    if (researchNotesById[researchId]?.content !== undefined) return
    setResearchNotesById((prev) => ({
      ...prev,
      [researchId]: { content: '', loading: true },
    }))
    try {
      const note = await apiClient.getResearchNotes(researchId)
      setResearchNotesById((prev) => ({
        ...prev,
        [researchId]: { content: note.content, loading: false },
      }))
    } catch (err) {
      setResearchNotesById((prev) => ({
        ...prev,
        [researchId]: {
          content: '',
          loading: false,
          error:
            err instanceof Error
              ? err.message
              : 'Unable to load research notes.',
        },
      }))
    }
  }

  useEffect(() => {
    if (!isAuthenticated) return
    let cancelled = false

    Promise.all([
      apiClient.getProgressSummary(),
      apiClient.listSpeakingSessions(50, 0),
      apiClient.listResearchSessions(50, 0),
    ])
      .then(([prog, spk, res]) => {
        if (cancelled) return
        setSummary(prog)
        setSpeakingSessions(spk.items)
        setResearchSessions(res.items)
        setError(null)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : 'Unable to load history.',
          )
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [isAuthenticated])

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-8 px-4 py-6 sm:px-10 sm:py-8">
      <div className="flex flex-wrap items-start justify-between gap-4 sm:items-center">
        <div>
          <h1 className="font-serif text-3xl text-ink">Progress</h1>
          <p className="mt-1 text-sm text-ink-soft">
            Revisit speaking sessions, transcripts, improvements, and metrics.
          </p>
        </div>

        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-surface/70 px-5 py-2 text-xs font-semibold text-ink transition-colors hover:border-ink/30 hover:bg-surface"
        >
          <ArrowLeft size={14} />
          Practice
        </button>
      </div>

      {!isAuthenticated ? (
        <div className="rounded-2xl border border-line bg-surface/80 p-8 text-center">
          <p className="text-sm text-ink-soft">
            Sign in to view your saved speaking and deep research sessions.
          </p>
          <button
            type="button"
            onClick={onRequestAuth}
            className="mt-4 rounded-full bg-accent px-7 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-accent-deep"
          >
            Sign in
          </button>
        </div>
      ) : loading ? (
        <p className="text-sm text-ink-faint">Loading your sessions…</p>
      ) : error ? (
        <p className="text-sm text-accent">{error}</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 sm:gap-4">
            <div className="rounded-2xl border border-line bg-surface/75 p-4">
              <p className="text-xs text-ink-faint">Current streak</p>
              <p className="mt-1 font-serif text-2xl text-ink">
                {summary?.current_streak_days ?? 0}{' '}
                {(summary?.current_streak_days ?? 0) === 1 ? 'day' : 'days'}
              </p>
            </div>
            <div className="rounded-2xl border border-line bg-surface/75 p-4">
              <p className="text-xs text-ink-faint">Longest streak</p>
              <p className="mt-1 font-serif text-2xl text-ink">
                {summary?.longest_streak_days ?? 0}{' '}
                {(summary?.longest_streak_days ?? 0) === 1 ? 'day' : 'days'}
              </p>
            </div>
            <div className="rounded-2xl border border-line bg-surface/75 p-4">
              <p className="text-xs text-ink-faint">Completed speaking</p>
              <p className="mt-1 font-serif text-2xl text-ink">
                {summary?.total_completed_speaking_sessions ?? 0}
              </p>
            </div>
            <div className="rounded-2xl border border-line bg-surface/75 p-4">
              <p className="text-xs text-ink-faint">Speaking time</p>
              <p className="mt-1 font-serif text-2xl text-ink">
                {formatTotalDuration(
                  summary?.total_speaking_duration_seconds ?? 0,
                )}
              </p>
            </div>
            <div className="col-span-2 rounded-2xl border border-line bg-surface/75 p-4 sm:col-span-1">
              <p className="text-xs text-ink-faint">Words spoken</p>
              <p className="mt-1 font-serif text-2xl text-ink">
                {(summary?.total_words_spoken ?? 0).toLocaleString()}
              </p>
            </div>
          </div>

          <CalendarHeatmap days={summary?.heatmap ?? []} />

          <PerformanceGraphs metrics={summary?.session_metrics ?? []} />

          <section className="space-y-3">
            <h2 className="text-xs font-medium uppercase tracking-[0.16em] text-ink-faint">
              Speaking sessions ({speakingSessions.length})
            </h2>
            {speakingSessions.length === 0 ? (
              <p className="rounded-2xl border border-line bg-surface/60 p-5 text-sm text-ink-faint">
                No speaking sessions recorded yet.
              </p>
            ) : (
              <div className="space-y-3">
                {speakingSessions.map((s) => {
                  const open = expandedId === s.id
                  return (
                    <div
                      key={s.id}
                      className="rounded-2xl border border-line bg-surface/80 p-5"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <button
                          type="button"
                          onClick={() => setExpandedId(open ? null : s.id)}
                          className="flex flex-1 items-start justify-between gap-4 text-left"
                        >
                          <div className="space-y-1">
                            <p className="font-serif text-lg text-ink">
                              “{s.topic}”
                            </p>
                            <p className="text-xs text-ink-faint">
                              {s.mode === 'deep_research'
                                ? 'Deep research'
                                : 'Off the cuff'}{' '}
                              · {s.actual_duration_seconds}s · {s.status}
                            </p>
                          </div>
                          {open ? (
                            <ChevronUp
                              size={18}
                              className="shrink-0 text-ink-faint"
                            />
                          ) : (
                            <ChevronDown
                              size={18}
                              className="shrink-0 text-ink-faint"
                            />
                          )}
                        </button>

                        <button
                          type="button"
                          onClick={() => {
                            setDeleteError(null)
                            setDeleteTarget({
                              kind: 'speaking',
                              id: s.id,
                              topic: s.topic,
                            })
                          }}
                          aria-label={`Delete speaking session ${s.topic}`}
                          title="Delete session"
                          className="shrink-0 rounded-full p-1.5 text-ink-faint transition-colors hover:bg-line/50 hover:text-accent"
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>

                      {open && (
                        <SessionReviewPanel
                          backendSessionId={s.id}
                          audioBlob={null}
                          durationSeconds={s.actual_duration_seconds}
                          isAuthenticated={isAuthenticated}
                          autoStart={false}
                        />
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </section>

          <section className="space-y-3">
            <h2 className="text-xs font-medium uppercase tracking-[0.16em] text-ink-faint">
              Deep research sessions ({researchSessions.length})
            </h2>
            {researchSessions.length === 0 ? (
              <p className="rounded-2xl border border-line bg-surface/60 p-5 text-sm text-ink-faint">
                No research sessions yet.
              </p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {researchSessions.map((r) => {
                  const open = expandedResearchId === r.id
                  const noteState = researchNotesById[r.id]
                  return (
                    <div
                      key={r.id}
                      className="rounded-2xl border border-line bg-surface/75 p-4"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => void handleToggleResearch(r.id)}
                          className="flex flex-1 items-start justify-between gap-3 text-left"
                        >
                          <div>
                            <p className="font-serif text-base text-ink">
                              “{r.topic}”
                            </p>
                            <p className="mt-1 text-xs text-ink-faint">
                              {r.category_id} · {r.research_duration_minutes}{' '}
                              min · {r.status}
                            </p>
                          </div>
                          {open ? (
                            <ChevronUp
                              size={16}
                              className="shrink-0 text-ink-faint"
                            />
                          ) : (
                            <ChevronDown
                              size={16}
                              className="shrink-0 text-ink-faint"
                            />
                          )}
                        </button>

                        <button
                          type="button"
                          onClick={() => {
                            setDeleteError(null)
                            setDeleteTarget({
                              kind: 'research',
                              id: r.id,
                              topic: r.topic,
                            })
                          }}
                          aria-label={`Delete research session ${r.topic}`}
                          title="Delete research session"
                          className="shrink-0 rounded-full p-1.5 text-ink-faint transition-colors hover:bg-line/50 hover:text-accent"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>

                      {open && (
                        <div className="mt-3 border-t border-line pt-3 text-xs text-ink-soft">
                          {noteState?.loading ? (
                            <p className="text-ink-faint">Loading notes…</p>
                          ) : noteState?.error ? (
                            <p className="text-accent">{noteState.error}</p>
                          ) : noteState?.content.trim() ? (
                            <p className="whitespace-pre-wrap leading-relaxed text-ink">
                              {noteState.content}
                            </p>
                          ) : (
                            <p className="italic text-ink-faint">
                              No notes saved for this session.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </section>
        </>
      )}

      {deleteTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm session deletion"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-sm rounded-2xl border border-line bg-surface p-6 shadow-xl">
            <h3 className="font-serif text-xl text-ink">
              Delete this session?
            </h3>
            <p className="mt-2 text-xs leading-relaxed text-ink-soft">
              This action cannot be undone.
              {deleteTarget.kind === 'research'
                ? ' Linked notes and speaking attempts for this research session will also be removed.'
                : ' Its transcript, improvements, and speech metrics will also be removed.'}
            </p>
            <p className="mt-2 truncate text-xs italic text-ink-faint">
              “{deleteTarget.topic}”
            </p>

            {deleteError && (
              <p className="mt-3 text-xs font-medium text-accent">
                {deleteError}
              </p>
            )}

            <div className="mt-5 flex items-center justify-end gap-2.5">
              <button
                type="button"
                disabled={deleting}
                onClick={() => {
                  setDeleteTarget(null)
                  setDeleteError(null)
                }}
                className="rounded-full border border-line bg-cream px-4 py-2 text-xs font-semibold text-ink transition-colors hover:bg-surface disabled:opacity-60"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void confirmDeleteSession()}
                className="rounded-full bg-accent px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-deep disabled:opacity-60"
              >
                {deleting ? 'Deleting…' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  )
}
