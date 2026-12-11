import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowLeft, Square } from 'lucide-react'
import {
  useSpeakingSession,
  type SpeakingCompletionResult,
} from '../hooks/useSpeakingSession'
import { apiClient } from '../lib/api'
import SessionReviewPanel from './SessionReviewPanel'
import { CountdownRing, MicStatusText } from './SpeakingControls'

interface SpeakingSessionProps {
  topic: string
  durationMinutes: number
  onExit: () => void
  onComplete?: (result: SpeakingCompletionResult) => void
  isAuthenticated?: boolean
  onRequestAuth?: () => void
  onOpenGeminiSetup?: () => void
}

export default function SpeakingSession({
  topic,
  durationMinutes,
  onExit,
  onComplete,
  isAuthenticated = false,
  onRequestAuth,
  onOpenGeminiSetup,
}: SpeakingSessionProps) {
  const [backendSessionId, setBackendSessionId] = useState<string | null>(null)
  const [lastDurationSeconds, setLastDurationSeconds] = useState(0)
  const [syncError, setSyncError] = useState<string | null>(null)
  const backendSessionIdRef = useRef<string | null>(null)
  const completionResultRef = useRef<SpeakingCompletionResult | null>(null)

  const syncWithBackend = useCallback(async () => {
    if (!isAuthenticated) return
    setSyncError(null)
    try {
      let sid = backendSessionIdRef.current
      if (!sid) {
        const created = await apiClient.createSpeakingSession({
          mode: 'off_the_cuff',
          topic,
          planned_duration_minutes: durationMinutes,
        })
        sid = created.id
        backendSessionIdRef.current = sid
        setBackendSessionId(sid)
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
  }, [durationMinutes, isAuthenticated, topic])

  useEffect(() => {
    if (!isAuthenticated) return
    let cancelled = false
    apiClient
      .createSpeakingSession({
        mode: 'off_the_cuff',
        topic,
        planned_duration_minutes: durationMinutes,
      })
      .then((created) => {
        if (cancelled) return
        backendSessionIdRef.current = created.id
        setBackendSessionId(created.id)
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
  }, [durationMinutes, isAuthenticated, topic])

  const handleComplete = useCallback(
    (result: SpeakingCompletionResult) => {
      completionResultRef.current = result
      setLastDurationSeconds(result.actualDurationSeconds)
      onComplete?.(result)

      const sid = backendSessionIdRef.current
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
    [isAuthenticated, onComplete, syncWithBackend],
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
    durationMinutes,
    onComplete: handleComplete,
  })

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
          {durationMinutes} min session
        </span>
      </header>

      <main className="flex flex-1 flex-col items-center justify-center gap-8 px-6 py-10">
        <p className="max-w-2xl break-words text-center font-serif text-2xl font-medium italic leading-snug text-ink sm:text-3xl">
          “{topic}”
        </p>

        {finished ? (
          <div className="flex w-full flex-col items-center gap-5 text-center">
            <p className="font-serif text-3xl text-ink">
              {endReason === 'manual' ? 'Session complete.' : "Time's up."}
            </p>
            <p className="max-w-sm text-sm leading-relaxed text-ink-soft">
              {micStatus === 'recording' || micStatus === 'pending'
                ? 'Your session has ended.'
                : 'Your session has ended. The microphone was not available, so nothing was recorded.'}
            </p>

            <SessionReviewPanel
              backendSessionId={backendSessionId}
              audioBlob={audioBlob}
              durationSeconds={lastDurationSeconds}
              isAuthenticated={isAuthenticated}
              syncError={syncError}
              onRetrySync={() => void syncWithBackend()}
              onRequestAuth={onRequestAuth}
              onOpenGeminiSetup={onOpenGeminiSetup}
            />

            <button
              type="button"
              onClick={onExit}
              className="rounded-full bg-ink px-8 py-3.5 text-sm font-semibold text-cream transition-colors hover:bg-ink/85"
            >
              Back to homepage
            </button>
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
      </main>
    </div>
  )
}
