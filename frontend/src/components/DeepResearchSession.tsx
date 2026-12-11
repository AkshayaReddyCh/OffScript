import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  Check,
  Clock,
  FileText,
  Mic,
  RefreshCw,
  Square,
} from 'lucide-react'
import {
  useSpeakingSession,
  type SpeakingCompletionResult,
} from '../hooks/useSpeakingSession'
import { apiClient } from '../lib/api'
import {
  createRecordId,
  sessionStore,
  type ResearchSessionStatus,
} from '../lib/persistence'
import { formatTime } from '../lib/time'
import { DurationSelector } from './Selectors'
import SessionReviewPanel from './SessionReviewPanel'
import { CountdownRing, MicStatusText } from './SpeakingControls'

type DeepResearchStage = 'research' | 'transition' | 'speaking'
type ResearchEndReason = 'timer' | 'early'
type SaveState = 'idle' | 'saving' | 'saved' | 'local-only' | 'error'

interface DeepResearchSessionProps {
  topic: string
  categoryId: string
  researchDurationMinutes: number
  speakingDurationMinutes: number
  onSpeakingDurationChange: (minutes: number) => void
  onExit: () => void
  isAuthenticated?: boolean
  onRequestAuth?: () => void
  onOpenGeminiSetup?: () => void
}

function countWords(text: string): number {
  const trimmed = text.trim()
  return trimmed ? trimmed.split(/\s+/).length : 0
}

interface ResearchSpeakingStageProps {
  topic: string
  notes: string
  speakingDurationMinutes: number
  onSpeakingDurationChange: (minutes: number) => void
  onSpeakingComplete: (result: SpeakingCompletionResult) => void
  onSpeakAgain: () => void
  onExit: () => void
  savedSpeakingCount: number
  backendResearchId: string | null
  isAuthenticated: boolean
  onRequestAuth?: () => void
  onOpenGeminiSetup?: () => void
}

function ResearchSpeakingStage({
  topic,
  notes,
  speakingDurationMinutes,
  onSpeakingDurationChange,
  onSpeakingComplete,
  onSpeakAgain,
  onExit,
  savedSpeakingCount,
  backendResearchId,
  isAuthenticated,
  onRequestAuth,
  onOpenGeminiSetup,
}: ResearchSpeakingStageProps) {
  const [backendSpeakingId, setBackendSpeakingId] = useState<string | null>(
    null,
  )
  const [lastDurationSeconds, setLastDurationSeconds] = useState(0)
  const [syncError, setSyncError] = useState<string | null>(() =>
    isAuthenticated && !backendResearchId
      ? 'Research session is not synced to your account yet.'
      : null,
  )
  const backendSpeakingIdRef = useRef<string | null>(null)
  const completionResultRef = useRef<SpeakingCompletionResult | null>(null)

  const syncWithBackend = useCallback(async () => {
    if (!isAuthenticated) return
    if (!backendResearchId) {
      setSyncError('Research session is not synced to your account yet.')
      return
    }
    setSyncError(null)
    try {
      let sid = backendSpeakingIdRef.current
      if (!sid) {
        const created = await apiClient.createSpeakingSession({
          mode: 'deep_research',
          topic,
          planned_duration_minutes: speakingDurationMinutes,
          research_session_id: backendResearchId,
        })
        sid = created.id
        backendSpeakingIdRef.current = sid
        setBackendSpeakingId(sid)
      }
      const completed = completionResultRef.current
      if (completed && sid) {
        await apiClient.updateSpeakingSession(sid, {
          status: 'completed',
          actual_duration_seconds: completed.actualDurationSeconds,
          ended_at: completed.endedAt,
        })
      }
    } catch (err) {
      setSyncError(
        err instanceof Error
          ? err.message
          : 'Unable to sync speaking session with server.',
      )
    }
  }, [backendResearchId, isAuthenticated, speakingDurationMinutes, topic])

  useEffect(() => {
    if (!isAuthenticated || !backendResearchId) return
    let cancelled = false
    apiClient
      .createSpeakingSession({
        mode: 'deep_research',
        topic,
        planned_duration_minutes: speakingDurationMinutes,
        research_session_id: backendResearchId,
      })
      .then((created) => {
        if (cancelled) return
        backendSpeakingIdRef.current = created.id
        setBackendSpeakingId(created.id)
        setSyncError(null)
      })
      .catch((err) => {
        if (cancelled) return
        setSyncError(
          err instanceof Error
            ? err.message
            : 'Unable to create speaking session on server.',
        )
      })
    return () => {
      cancelled = true
    }
  }, [backendResearchId, isAuthenticated, speakingDurationMinutes, topic])

  const handleComplete = useCallback(
    (result: SpeakingCompletionResult) => {
      completionResultRef.current = result
      setLastDurationSeconds(result.actualDurationSeconds)
      onSpeakingComplete(result)

      const sid = backendSpeakingIdRef.current
      if (!isAuthenticated) return
      if (!sid) {
        void syncWithBackend()
        return
      }
      void apiClient
        .updateSpeakingSession(sid, {
          status: 'completed',
          actual_duration_seconds: result.actualDurationSeconds,
          ended_at: result.endedAt,
        })
        .then(() => {
          setSyncError(null)
        })
        .catch((err) => {
          setSyncError(
            err instanceof Error
              ? err.message
              : 'Unable to mark speaking session as completed.',
          )
        })
    },
    [isAuthenticated, onSpeakingComplete, syncWithBackend],
  )

  const {
    totalSeconds,
    secondsLeft,
    finished,
    endReason,
    micStatus,
    audioBlob,
    endSession,
  } = useSpeakingSession({
    durationMinutes: speakingDurationMinutes,
    onComplete: handleComplete,
  })

  const wordCount = countWords(notes)

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center justify-between px-6 py-5 sm:px-10">
        <button
          type="button"
          onClick={onExit}
          className="inline-flex items-center gap-2 text-sm text-ink-soft transition-colors hover:text-ink"
        >
          <ArrowLeft size={16} strokeWidth={2} />
          Offscript
        </button>
        <span className="text-[13px] text-ink-faint">
          Stage 2 · Speak about research · {speakingDurationMinutes} min
        </span>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-6 py-8 sm:py-10">
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-10">
          <section className="flex flex-col items-center gap-8 text-center lg:col-span-7">
            <div className="space-y-2">
              <p className="text-[11px] uppercase tracking-[0.18em] text-ink-faint">
                Speaking prompt
              </p>
              <p className="max-w-2xl break-words font-serif text-2xl font-medium italic leading-snug text-ink sm:text-3xl">
                “{topic}”
              </p>
            </div>

            {finished ? (
              <div className="flex flex-col items-center gap-6 text-center">
                <p className="font-serif text-3xl text-ink">
                  {endReason === 'manual' ? 'Session complete.' : "Time's up."}
                </p>
                <div className="max-w-md space-y-2 text-sm leading-relaxed text-ink-soft">
                  <p>
                    {micStatus === 'recording' || micStatus === 'pending'
                      ? 'Your speaking session has ended.'
                      : 'Your speaking session has ended. The microphone was not available, so nothing was recorded.'}
                  </p>
                  <p className="text-xs text-ink-faint">
                    {isAuthenticated
                      ? syncError
                        ? `Cloud sync failed (${syncError}). Local recovery draft kept (#${savedSpeakingCount}).`
                        : `Research notes and speaking session ${savedSpeakingCount > 1 ? `(#${savedSpeakingCount}) ` : ''}synced to your account.`
                      : `Local recovery draft only ${savedSpeakingCount > 1 ? `(#${savedSpeakingCount}) ` : ''}— sign in to save to your account.`}
                  </p>
                </div>

                <DurationSelector
                  duration={speakingDurationMinutes}
                  onChange={onSpeakingDurationChange}
                  min={1}
                  max={10}
                  label="Speak again for"
                  ariaLabel="Research follow-up speaking duration in minutes"
                />

                <div className="flex flex-wrap items-center justify-center gap-3">
                  <button
                    type="button"
                    onClick={onSpeakAgain}
                    className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-surface/70 px-7 py-3.5 text-sm font-semibold text-ink transition-all hover:border-ink/30 hover:bg-surface active:scale-[0.98]"
                  >
                    <RefreshCw size={15} strokeWidth={2} />
                    Speak again · {speakingDurationMinutes} min
                  </button>
                  <button
                    type="button"
                    onClick={onExit}
                    className="rounded-full bg-ink px-8 py-3.5 text-sm font-semibold text-cream transition-colors hover:bg-ink/85"
                  >
                    Back to homepage
                  </button>
                </div>

                <SessionReviewPanel
                  backendSessionId={backendSpeakingId}
                  audioBlob={audioBlob}
                  durationSeconds={lastDurationSeconds}
                  isAuthenticated={isAuthenticated}
                  syncError={syncError}
                  onRetrySync={() => void syncWithBackend()}
                  onRequestAuth={onRequestAuth}
                  onOpenGeminiSetup={onOpenGeminiSetup}
                />
              </div>
            ) : (
              <>
                <CountdownRing
                  secondsLeft={secondsLeft}
                  totalSeconds={totalSeconds}
                  finished={finished}
                />

                <div className="flex flex-col items-center gap-3">
                  <MicStatusText micStatus={micStatus} />

                  {isAuthenticated && syncError && (
                    <p className="max-w-sm text-center text-xs text-accent">
                      Server sync issue: {syncError}
                    </p>
                  )}

                  <button
                    type="button"
                    onClick={endSession}
                    className="inline-flex items-center gap-2.5 rounded-full border border-ink/15 bg-surface/70 px-8 py-3.5 text-sm font-semibold text-ink transition-all hover:border-ink/30 hover:bg-surface active:scale-[0.98]"
                  >
                    <Square size={14} strokeWidth={2.5} />
                    End session
                  </button>
                </div>
              </>
            )}
          </section>

          <aside className="rounded-2xl border border-line bg-surface/80 p-5 shadow-xs sm:p-6 lg:col-span-5">
            <div className="mb-3 flex items-center justify-between gap-2 border-b border-line pb-3">
              <span className="inline-flex items-center gap-2 text-xs font-medium uppercase tracking-[0.14em] text-ink-soft">
                <FileText size={14} strokeWidth={2} />
                Research notes
              </span>
              <span className="text-xs text-ink-faint">
                {wordCount} {wordCount === 1 ? 'word' : 'words'}
              </span>
            </div>
            <div className="max-h-[26rem] overflow-y-auto pr-1 text-left">
              {notes.trim() ? (
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                  {notes}
                </p>
              ) : (
                <p className="text-sm italic text-ink-faint">
                  No notes were written during the research stage.
                </p>
              )}
            </div>
          </aside>
        </div>
      </main>
    </div>
  )
}

export default function DeepResearchSession({
  topic,
  categoryId,
  researchDurationMinutes,
  speakingDurationMinutes,
  onSpeakingDurationChange,
  onExit,
  isAuthenticated = false,
  onRequestAuth,
  onOpenGeminiSetup,
}: DeepResearchSessionProps) {
  const [researchSessionId] = useState(() => createRecordId('res'))
  const [noteId] = useState(() => createRecordId('note'))
  const [sessionCreatedAt] = useState(() => new Date().toISOString())
  const [backendResearchId, setBackendResearchId] = useState<string | null>(
    null,
  )
  const backendResearchIdRef = useRef<string | null>(null)

  const [stage, setStage] = useState<DeepResearchStage>('research')
  const [researchEndReason, setResearchEndReason] =
    useState<ResearchEndReason | null>(null)
  const [notes, setNotes] = useState('')
  const [saveState, setSaveState] = useState<SaveState>(() =>
    isAuthenticated ? 'idle' : 'local-only',
  )
  const [syncError, setSyncError] = useState<string | null>(() =>
    isAuthenticated && !backendResearchId
      ? 'Research session is not synced to your account yet.'
      : null,
  )
  const [speakingAttempt, setSpeakingAttempt] = useState(1)
  const [savedSpeakingCount, setSavedSpeakingCount] = useState(0)

  const totalResearchSeconds = Math.max(1, researchDurationMinutes) * 60
  const [researchSecondsLeft, setResearchSecondsLeft] =
    useState(totalResearchSeconds)

  const notesRef = useRef(notes)
  const autosaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const researchFinishedRef = useRef(false)

  const persistSessionStatus = useCallback(
    (status: ResearchSessionStatus) => {
      sessionStore.saveResearchSession({
        id: researchSessionId,
        topic,
        categoryId,
        researchDurationMinutes,
        status,
        createdAt: sessionCreatedAt,
        updatedAt: new Date().toISOString(),
      })

      const remoteId = backendResearchIdRef.current
      if (isAuthenticated && remoteId && status !== 'researching') {
        const backendStatus =
          status === 'ready-to-speak' ? 'ready_to_speak' : status
        void apiClient
          .updateResearchSession(remoteId, { status: backendStatus })
          .catch((err) => {
            setSyncError(
              err instanceof Error
                ? err.message
                : 'Unable to update research session status.',
            )
          })
      }
    },
    [
      categoryId,
      isAuthenticated,
      researchDurationMinutes,
      researchSessionId,
      sessionCreatedAt,
      topic,
    ],
  )

  const flushSaveNotes = useCallback(
    async (contentOverride?: string) => {
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current)
        autosaveTimerRef.current = null
      }
      const content = contentOverride ?? notesRef.current
      const now = new Date().toISOString()
      const localOk = sessionStore.saveResearchNote({
        id: noteId,
        researchSessionId,
        topic,
        content,
        createdAt: sessionCreatedAt,
        updatedAt: now,
      })

      if (!isAuthenticated) {
        setSaveState(localOk ? 'local-only' : 'error')
        return
      }

      const remoteId = backendResearchIdRef.current
      if (!remoteId) {
        setSaveState('error')
        setSyncError('Research session is not synced to your account yet.')
        return
      }

      setSaveState('saving')
      try {
        await apiClient.upsertResearchNotes(remoteId, content)
        setSyncError(null)
        setSaveState('saved')
      } catch (err) {
        setSaveState('error')
        setSyncError(
          err instanceof Error
            ? err.message
            : 'Unable to save research notes to server.',
        )
      }
    },
    [isAuthenticated, noteId, researchSessionId, sessionCreatedAt, topic],
  )

  const retryCloudSync = useCallback(async () => {
    if (!isAuthenticated) return
    setSyncError(null)
    setSaveState('saving')
    try {
      let remoteId = backendResearchIdRef.current
      if (!remoteId) {
        const created = await apiClient.createResearchSession({
          topic,
          category_id: categoryId,
          research_duration_minutes: researchDurationMinutes,
        })
        remoteId = created.id
        backendResearchIdRef.current = remoteId
        setBackendResearchId(remoteId)
      }
      await apiClient.upsertResearchNotes(remoteId, notesRef.current)
      setSaveState('saved')
    } catch (err) {
      setSaveState('error')
      setSyncError(
        err instanceof Error
          ? err.message
          : 'Unable to sync research session with server.',
      )
    }
  }, [categoryId, isAuthenticated, researchDurationMinutes, topic])

  // Initialize research session record (local recovery draft + backend if authenticated)
  useEffect(() => {
    persistSessionStatus('researching')
    let cancelled = false
    if (isAuthenticated) {
      apiClient
        .createResearchSession({
          topic,
          category_id: categoryId,
          research_duration_minutes: researchDurationMinutes,
        })
        .then((created) => {
          if (cancelled) return
          backendResearchIdRef.current = created.id
          setBackendResearchId(created.id)
          setSyncError(null)
          if (notesRef.current.trim().length > 0) {
            setSaveState('saving')
            return apiClient
              .upsertResearchNotes(created.id, notesRef.current)
              .then(() => {
                if (!cancelled) setSaveState('saved')
              })
          }
        })
        .catch((err) => {
          if (cancelled) return
          setSaveState('error')
          setSyncError(
            err instanceof Error
              ? err.message
              : 'Unable to create research session on server.',
          )
        })
    }
    return () => {
      cancelled = true
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current)
        autosaveTimerRef.current = null
      }
      const content = notesRef.current
      if (content.trim().length > 0) {
        sessionStore.saveResearchNote({
          id: noteId,
          researchSessionId,
          topic,
          content,
          createdAt: sessionCreatedAt,
          updatedAt: new Date().toISOString(),
        })
      }
    }
  }, [
    categoryId,
    isAuthenticated,
    noteId,
    persistSessionStatus,
    researchDurationMinutes,
    researchSessionId,
    sessionCreatedAt,
    topic,
  ])

  const completeResearchStage = useCallback(
    (reason: ResearchEndReason) => {
      if (researchFinishedRef.current) return
      researchFinishedRef.current = true
      flushSaveNotes()
      persistSessionStatus('ready-to-speak')
      setResearchEndReason(reason)
      setStage('transition')
    },
    [flushSaveNotes, persistSessionStatus],
  )

  // Stage A wall-clock countdown
  useEffect(() => {
    if (stage !== 'research') return
    const endAt = Date.now() + totalResearchSeconds * 1000

    const id = setInterval(() => {
      const left = Math.max(0, Math.ceil((endAt - Date.now()) / 1000))
      setResearchSecondsLeft(left)
      if (left <= 0) {
        clearInterval(id)
        completeResearchStage('timer')
      }
    }, 250)

    return () => clearInterval(id)
  }, [stage, totalResearchSeconds, completeResearchStage])

  function handleNotesChange(next: string) {
    setNotes(next)
    notesRef.current = next
    setSaveState('saving')

    if (autosaveTimerRef.current) {
      clearTimeout(autosaveTimerRef.current)
    }
    autosaveTimerRef.current = setTimeout(() => {
      flushSaveNotes(next)
    }, 350)
  }

  function handleStartSpeaking() {
    flushSaveNotes()
    persistSessionStatus('speaking')
    setStage('speaking')
  }

  const handleSpeakingComplete = useCallback(
    (result: SpeakingCompletionResult) => {
      sessionStore.saveSpeakingSession({
        id: createRecordId('spk'),
        researchSessionId,
        mode: 'deep-research',
        topic,
        plannedDurationMinutes: speakingDurationMinutes,
        actualDurationSeconds: result.actualDurationSeconds,
        micStatus: result.micStatus,
        startedAt: result.startedAt,
        endedAt: result.endedAt,
      })
      persistSessionStatus('completed')
      setSavedSpeakingCount((count) => count + 1)
    },
    [
      persistSessionStatus,
      researchSessionId,
      speakingDurationMinutes,
      topic,
    ],
  )

  function handleExit() {
    flushSaveNotes()
    onExit()
  }

  if (stage === 'speaking') {
    return (
      <ResearchSpeakingStage
        key={speakingAttempt}
        topic={topic}
        notes={notes}
        speakingDurationMinutes={speakingDurationMinutes}
        onSpeakingDurationChange={onSpeakingDurationChange}
        onSpeakingComplete={handleSpeakingComplete}
        onSpeakAgain={() => setSpeakingAttempt((n) => n + 1)}
        onExit={handleExit}
        savedSpeakingCount={savedSpeakingCount}
        backendResearchId={backendResearchId}
        isAuthenticated={isAuthenticated}
        onRequestAuth={onRequestAuth}
        onOpenGeminiSetup={onOpenGeminiSetup}
      />
    )
  }

  const wordCount = countWords(notes)
  const lowResearchTime = researchSecondsLeft <= 60

  const saveStatusLabel =
    saveState === 'saving'
      ? 'Saving to cloud…'
      : saveState === 'saved'
        ? 'Saved to cloud'
        : saveState === 'local-only'
          ? 'Local draft only'
          : saveState === 'error'
            ? 'Cloud sync failed (draft kept)'
            : isAuthenticated
              ? 'Ready'
              : 'Local draft only'

  if (stage === 'transition') {
    return (
      <div className="flex min-h-screen flex-col">
        <header className="flex items-center justify-between px-6 py-5 sm:px-10">
          <button
            type="button"
            onClick={handleExit}
            className="inline-flex items-center gap-2 text-sm text-ink-soft transition-colors hover:text-ink"
          >
            <ArrowLeft size={16} strokeWidth={2} />
            Offscript
          </button>
          <span className="text-[13px] text-ink-faint">
            Deep research · Ready to speak
          </span>
        </header>

        <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center gap-8 px-6 py-10 text-center">
          <div className="space-y-3">
            <p className="text-[11px] uppercase tracking-[0.18em] text-ink-faint">
              Stage 1 complete
            </p>
            <h1 className="font-serif text-3xl text-ink sm:text-4xl">
              {researchEndReason === 'timer'
                ? "Research time's up."
                : 'Research complete.'}
            </h1>
            <p className="mx-auto max-w-md text-sm leading-relaxed text-ink-soft">
              {isAuthenticated
                ? syncError
                  ? 'A local recovery draft was kept, but cloud sync failed. Retry syncing before speaking.'
                  : 'Your notes are saved to your account. Review them below, choose your speaking duration, and move into Stage 2 when you are ready.'
                : 'Your notes are kept as a local draft only. Sign in to save them to your account.'}
            </p>
          </div>

          <p className="max-w-2xl break-words font-serif text-2xl font-medium italic leading-snug text-ink sm:text-3xl">
            “{topic}”
          </p>

          <div className="w-full rounded-2xl border border-line bg-surface/80 p-4 text-left shadow-xs sm:p-5">
            <div className="mb-2 flex items-center justify-between gap-2 text-xs text-ink-faint">
              <span className="font-medium text-ink-soft">
                Your research notes
              </span>
              <span className="inline-flex items-center gap-2">
                {wordCount} {wordCount === 1 ? 'word' : 'words'} ·{' '}
                {saveStatusLabel}
                {isAuthenticated && syncError && (
                  <button
                    type="button"
                    onClick={() => void retryCloudSync()}
                    className="font-semibold text-accent underline-offset-2 hover:underline"
                  >
                    Retry
                  </button>
                )}
              </span>
            </div>
            {syncError && (
              <p className="mb-2 text-xs text-accent">{syncError}</p>
            )}
            <textarea
              value={notes}
              onChange={(e) => handleNotesChange(e.target.value)}
              rows={6}
              aria-label="Review or edit research notes before speaking"
              placeholder="No notes written yet — you can add final talking points here before speaking..."
              className="w-full resize-y rounded-lg bg-transparent text-sm leading-relaxed text-ink placeholder:text-ink-faint focus:outline-none"
            />
          </div>

          <DurationSelector
            duration={speakingDurationMinutes}
            onChange={onSpeakingDurationChange}
            min={1}
            max={10}
            label="Speak for"
            ariaLabel="Research follow-up speaking duration in minutes"
          />

          <div className="flex flex-wrap items-center justify-center gap-4">
            <button
              type="button"
              onClick={handleStartSpeaking}
              className="inline-flex items-center gap-2.5 rounded-full bg-accent px-9 py-4 text-base font-semibold text-white shadow-md transition-all hover:bg-accent-deep active:scale-[0.98]"
            >
              <Mic size={18} strokeWidth={2} />
              Start speaking · {speakingDurationMinutes} min
            </button>
            <button
              type="button"
              onClick={handleExit}
              className="rounded-full border border-ink/15 bg-surface/70 px-7 py-4 text-sm font-semibold text-ink transition-all hover:border-ink/30 hover:bg-surface"
            >
              Back to homepage
            </button>
          </div>
        </main>
      </div>
    )
  }

  const researchProgress =
    totalResearchSeconds > 0 ? researchSecondsLeft / totalResearchSeconds : 0

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center justify-between px-6 py-5 sm:px-10">
        <button
          type="button"
          onClick={handleExit}
          className="inline-flex items-center gap-2 text-sm text-ink-soft transition-colors hover:text-ink"
        >
          <ArrowLeft size={16} strokeWidth={2} />
          Offscript
        </button>

        <div className="flex items-center gap-4 text-[13px] text-ink-faint">
          <span className="hidden sm:inline">
            Stage 1 · Research · {researchDurationMinutes} min
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Check size={13} className="text-ink-faint" />
            {saveStatusLabel}
            {isAuthenticated && syncError && (
              <button
                type="button"
                onClick={() => void retryCloudSync()}
                className="ml-1 font-semibold text-accent underline-offset-2 hover:underline"
              >
                Retry
              </button>
            )}
          </span>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 pb-10 pt-2 sm:pt-4">
        {isAuthenticated && syncError && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-accent/30 bg-accent-soft px-4 py-2.5 text-xs text-accent-deep">
            <span>Cloud sync failed (local draft kept): {syncError}</span>
            <button
              type="button"
              onClick={() => void retryCloudSync()}
              className="rounded-full bg-accent px-3 py-1 font-semibold text-white hover:bg-accent-deep"
            >
              Retry sync
            </button>
          </div>
        )}
        <section className="flex flex-col justify-between gap-5 rounded-2xl border border-line bg-surface/75 p-5 sm:flex-row sm:items-center sm:p-6">
          <div className="space-y-1.5">
            <p className="text-[11px] uppercase tracking-[0.18em] text-ink-faint">
              Research topic
            </p>
            <h1 className="break-words font-serif text-2xl font-medium leading-snug text-ink sm:text-3xl">
              “{topic}”
            </h1>
          </div>

          <div className="flex shrink-0 items-center justify-between gap-4 border-t border-line pt-4 sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
            <div className="flex items-center gap-2">
              <Clock
                size={16}
                className={lowResearchTime ? 'text-accent' : 'text-ink-faint'}
              />
              <span
                className={`font-serif text-3xl tabular-nums tracking-tight ${
                  lowResearchTime ? 'text-accent' : 'text-ink'
                }`}
              >
                {formatTime(researchSecondsLeft)}
              </span>
            </div>

            <button
              type="button"
              onClick={() => completeResearchStage('early')}
              className="rounded-full border border-ink/15 bg-cream px-5 py-2 text-xs font-semibold text-ink transition-all hover:border-ink/30 hover:bg-surface active:scale-[0.98]"
            >
              Finish research early
            </button>
          </div>
        </section>

        <div className="h-1 w-full overflow-hidden rounded-full bg-line">
          <div
            className={`h-full transition-[width] duration-300 ease-linear ${
              lowResearchTime ? 'bg-accent' : 'bg-ink'
            }`}
            style={{ width: `${Math.max(0, Math.min(100, researchProgress * 100))}%` }}
          />
        </div>

        <section className="flex flex-1 flex-col rounded-2xl border border-line bg-surface/85 p-5 shadow-xs sm:p-7">
          <div className="mb-3 flex items-center justify-between text-xs text-ink-faint">
            <span className="font-medium uppercase tracking-[0.14em] text-ink-soft">
              Research notes
            </span>
            <span>
              {wordCount} {wordCount === 1 ? 'word' : 'words'}
            </span>
          </div>

          <textarea
            value={notes}
            onChange={(e) => handleNotesChange(e.target.value)}
            aria-label="Research notes"
            placeholder="Gather evidence, compare perspectives, structure key points, and note your conclusions..."
            className="min-h-[20rem] w-full flex-1 resize-y bg-transparent text-[15px] leading-relaxed text-ink placeholder:text-ink-faint focus:outline-none sm:min-h-[24rem]"
          />
        </section>
      </main>
    </div>
  )
}
