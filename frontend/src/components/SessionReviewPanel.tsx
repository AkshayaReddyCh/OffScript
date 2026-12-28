import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  BarChart3,
  Check,
  Loader2,
  RefreshCw,
  Sparkles,
  Volume2,
} from 'lucide-react'
import {
  apiClient,
  type BackendImprovement,
  type BackendSpeechFeedback,
  type BackendTranscript,
} from '../lib/api'
import {
  AI_CONFIG_CHANGED_EVENT,
  hasAiSttKey,
} from '../lib/aiConfig'

interface SessionReviewPanelProps {
  backendSessionId: string | null
  audioBlob: Blob | null
  durationSeconds?: number
  isAuthenticated: boolean
  autoStart?: boolean
  syncError?: string | null
  onRetrySync?: () => void
  onRequestAuth?: () => void
  onOpenGeminiSetup?: () => void
}

const IMPROVEMENT_TONES = [
  { id: 'concise', label: 'Concise' },
  { id: 'structured', label: 'Structured' },
  { id: 'conversational', label: 'Conversational' },
  { id: 'academic', label: 'Academic' },
] as const

export default function SessionReviewPanel({
  backendSessionId,
  audioBlob,
  durationSeconds = 0,
  isAuthenticated,
  autoStart = true,
  syncError = null,
  onRetrySync,
  onRequestAuth,
  onOpenGeminiSetup,
}: SessionReviewPanelProps) {
  const [transcript, setTranscript] = useState<BackendTranscript | null>(null)
  const [improvements, setImprovements] = useState<BackendImprovement[]>([])
  const [analysis, setAnalysis] = useState<BackendSpeechFeedback | null>(null)
  const [tone, setTone] = useState<string>('concise')
  const [hasAiKey, setHasAiKey] = useState<boolean>(() => hasAiSttKey())

  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [historyLoading, setHistoryLoading] = useState<boolean>(
    () => Boolean(isAuthenticated && backendSessionId && !audioBlob),
  )
  const [uploadStatus, setUploadStatus] = useState<
    'idle' | 'uploading' | 'uploaded' | 'error'
  >('idle')
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [remoteAudioBlob, setRemoteAudioBlob] = useState<Blob | null>(null)
  const [audioLoading, setAudioLoading] = useState<boolean>(false)
  const [audioError, setAudioError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const autoStartedForRef = useRef<string | null>(null)
  const uploadedForRef = useRef<string | null>(null)

  useEffect(() => {
    const syncKey = () => setHasAiKey(hasAiSttKey())
    window.addEventListener(AI_CONFIG_CHANGED_EVENT, syncKey)
    return () => window.removeEventListener(AI_CONFIG_CHANGED_EVENT, syncKey)
  }, [])

  const activeAudioBlob = audioBlob ?? remoteAudioBlob

  const playbackUrl = useMemo(() => {
    if (!activeAudioBlob) return null
    return URL.createObjectURL(activeAudioBlob)
  }, [activeAudioBlob])

  useEffect(() => {
    return () => {
      if (playbackUrl) {
        URL.revokeObjectURL(playbackUrl)
      }
    }
  }, [playbackUrl])

  const uploadRecordingToServer = useCallback(
    async (sessionId: string, blob: Blob) => {
      setUploadStatus('uploading')
      setUploadError(null)
      try {
        await apiClient.uploadRecording(
          sessionId,
          blob,
          Math.max(0, Math.round(durationSeconds)),
          true,
          true,
        )
        setUploadStatus('uploaded')
      } catch (err) {
        setUploadStatus('error')
        setUploadError(
          err instanceof Error
            ? err.message
            : 'Unable to save recording to server.',
        )
      }
    },
    [durationSeconds],
  )

  useEffect(() => {
    if (
      !isAuthenticated ||
      !backendSessionId ||
      !audioBlob ||
      uploadedForRef.current === backendSessionId
    ) {
      return
    }
    uploadedForRef.current = backendSessionId
    void Promise.resolve().then(() =>
      uploadRecordingToServer(backendSessionId, audioBlob),
    )
  }, [isAuthenticated, backendSessionId, audioBlob, uploadRecordingToServer])

  const loadRemoteRecording = useCallback(async (sessionId: string) => {
    setAudioLoading(true)
    setAudioError(null)
    try {
      const blob = await apiClient.fetchRecordingBlob(sessionId)
      setRemoteAudioBlob(blob)
    } catch (err) {
      setAudioError(
        err instanceof Error ? err.message : 'Unable to load recording.',
      )
    } finally {
      setAudioLoading(false)
    }
  }, [])

  const renderAudioPlayer = () => {
    if (!playbackUrl && !audioLoading && !audioError && uploadStatus === 'idle') {
      return null
    }
    return (
      <div className="space-y-2.5 rounded-xl border border-line bg-cream/60 px-4 py-3 text-left text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 font-medium text-ink-soft">
            <Volume2 size={14} className="text-accent" />
            Session recording
          </span>
          {uploadStatus === 'uploading' && (
            <span className="inline-flex items-center gap-1.5 text-ink-faint">
              <Loader2 size={12} className="animate-spin" />
              Saving to your account…
            </span>
          )}
          {uploadStatus === 'uploaded' && (
            <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-300">
              <Check size={12} />
              Saved securely to your account
            </span>
          )}
          {uploadStatus === 'error' && backendSessionId && audioBlob && (
            <button
              type="button"
              onClick={() =>
                void uploadRecordingToServer(backendSessionId, audioBlob)
              }
              className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1 font-semibold text-white hover:bg-accent-deep"
            >
              <RefreshCw size={11} />
              Retry upload
            </button>
          )}
        </div>

        {uploadError && (
          <p className="text-[11px] text-accent">{uploadError}</p>
        )}

        {audioLoading && (
          <div className="flex items-center gap-2 text-ink-faint">
            <Loader2 size={13} className="animate-spin" />
            <span>Loading recording…</span>
          </div>
        )}

        {audioError && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-accent">
            <span>{audioError}</span>
            {backendSessionId && (
              <button
                type="button"
                onClick={() => void loadRemoteRecording(backendSessionId)}
                className="inline-flex items-center gap-1 rounded-full border border-accent/40 bg-surface px-2.5 py-1 font-semibold text-accent-deep hover:bg-cream"
              >
                <RefreshCw size={11} />
                Retry playback
              </button>
            )}
          </div>
        )}

        {playbackUrl && (
          <audio
            controls
            controlsList="nodownload"
            onContextMenu={(e) => e.preventDefault()}
            onError={() =>
              setAudioError('Playback failed. Please try loading the recording again.')
            }
            preload="metadata"
            src={playbackUrl}
            className="h-9 w-full"
          />
        )}
      </div>
    )
  }

  const runDirectTranscription = useCallback(
    async (sessionId: string, blob: Blob) => {
      setBusyAction('transcribe')
      setError(null)
      setNotice(null)
      try {
        const result = await apiClient.transcribeAudioDirect(sessionId, blob)
        setTranscript(result.transcript)
        if (result.improvement) {
          const imps = await apiClient.listImprovements(sessionId)
          setImprovements(imps.items)
        } else if (result.improvement_error) {
          setNotice(`Improvement skipped: ${result.improvement_error}`)
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Unable to transcribe audio.',
        )
      } finally {
        setBusyAction(null)
      }
    },
    [],
  )

  // Load existing transcript/improvements/analysis and recording when viewing history
  useEffect(() => {
    if (!isAuthenticated || !backendSessionId) return
    let cancelled = false

    if (!audioBlob) {
      void Promise.resolve().then(() => loadRemoteRecording(backendSessionId))
    }

    void Promise.allSettled([
      apiClient.getTranscript(backendSessionId),
      apiClient.listImprovements(backendSessionId),
      apiClient.getSpeechAnalysis(backendSessionId),
    ])
      .then(([tRes, impsRes, fbRes]) => {
        if (cancelled) return
        if (tRes.status === 'fulfilled') setTranscript(tRes.value)
        if (impsRes.status === 'fulfilled') setImprovements(impsRes.value.items)
        if (fbRes.status === 'fulfilled') setAnalysis(fbRes.value)
      })
      .finally(() => {
        if (!cancelled) setHistoryLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [isAuthenticated, backendSessionId, audioBlob, loadRemoteRecording])

  // Automatically transcribe and generate an improved transcript after speaking finishes
  useEffect(() => {
    if (
      !autoStart ||
      !isAuthenticated ||
      !backendSessionId ||
      !audioBlob ||
      !hasAiKey ||
      autoStartedForRef.current === backendSessionId
    ) {
      return
    }
    autoStartedForRef.current = backendSessionId
    void Promise.resolve().then(() =>
      runDirectTranscription(backendSessionId, audioBlob),
    )
  }, [
    autoStart,
    isAuthenticated,
    backendSessionId,
    audioBlob,
    hasAiKey,
    runDirectTranscription,
  ])

  if (!isAuthenticated) {
    return (
      <div className="mt-4 w-full max-w-xl space-y-3 rounded-2xl border border-line bg-surface/75 p-5 text-center">
        {renderAudioPlayer()}
        <p className="text-sm text-ink-soft">
          Sign in to save your recording to your account, transcribe your
          speech, and view your speech metrics.
        </p>
        {onRequestAuth && (
          <button
            type="button"
            onClick={onRequestAuth}
            className="mt-1 rounded-full border border-ink/15 bg-cream px-5 py-2 text-xs font-semibold text-ink transition-colors hover:border-ink/30 hover:bg-surface"
          >
            Sign in to sync
          </button>
        )}
      </div>
    )
  }

  if (!backendSessionId) {
    if (syncError) {
      return (
        <div className="mt-4 w-full max-w-xl space-y-3 rounded-2xl border border-accent/30 bg-accent-soft/50 p-5 text-center">
          {renderAudioPlayer()}
          <p className="text-sm font-medium text-accent-deep">
            Could not save speaking session to your account: {syncError}
          </p>
          {onRetrySync && (
            <button
              type="button"
              onClick={onRetrySync}
              className="inline-flex items-center gap-1.5 rounded-full bg-accent px-5 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-deep"
            >
              <RefreshCw size={12} />
              Retry saving session
            </button>
          )}
        </div>
      )
    }
    return (
      <div className="mt-4 w-full max-w-xl space-y-3 text-center">
        {renderAudioPlayer()}
        <div className="flex items-center justify-center gap-2 text-xs text-ink-faint">
          <Loader2 size={14} className="animate-spin" />
          <span>Connecting to your session…</span>
        </div>
      </div>
    )
  }

  async function handleGenerateImprovement() {
    if (!backendSessionId) return
    setBusyAction('improve')
    setError(null)
    setNotice(null)
    try {
      const created = await apiClient.generateImprovement(
        backendSessionId,
        { tone },
        true,
      )
      setImprovements((prev) => [
        created,
        ...prev.map((item) => ({ ...item, is_selected: false })),
      ])
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to improve transcript.',
      )
    } finally {
      setBusyAction(null)
    }
  }

  async function handleSelectImprovement(improvementId: string) {
    setBusyAction('select')
    setError(null)
    try {
      const updated = await apiClient.selectImprovement(improvementId)
      setImprovements((prev) =>
        prev.map((item) => ({
          ...item,
          is_selected: item.id === updated.id,
        })),
      )
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to select version.',
      )
    } finally {
      setBusyAction(null)
    }
  }

  async function handleAnalyzeSpeech() {
    if (!backendSessionId) return
    setBusyAction('analyze')
    setError(null)
    try {
      const result = await apiClient.analyzeSpeakingSession(backendSessionId)
      setAnalysis(result)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to analyze speech.',
      )
    } finally {
      setBusyAction(null)
    }
  }

  const hasCompletedTranscript =
    transcript?.transcription_status === 'completed' &&
    Boolean(transcript.original_text)

  const selectedImprovement =
    improvements.find((i) => i.is_selected) ?? improvements[0] ?? null
  const improvementFeedback = selectedImprovement?.improvement_preferences?.feedback
  const couldBeImproved = Array.isArray(improvementFeedback?.could_be_improved)
    ? improvementFeedback.could_be_improved
    : []
  const whatImproved = Array.isArray(improvementFeedback?.what_improved)
    ? improvementFeedback.what_improved
    : []
  const hasFeedback = couldBeImproved.length > 0 || whatImproved.length > 0

  return (
    <div className="mt-4 w-full max-w-4xl space-y-5 rounded-2xl border border-line bg-surface/80 p-5 text-left sm:p-6">
      {renderAudioPlayer()}

      {audioBlob && !hasCompletedTranscript && !hasAiKey && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-cream/70 px-4 py-3 text-xs text-ink-soft">
          <span>
            Connect your AI provider to transcribe this recording and generate
            improvements.
          </span>
          {onOpenGeminiSetup && (
            <button
              type="button"
              onClick={onOpenGeminiSetup}
              className="rounded-full bg-accent px-4 py-1.5 font-semibold text-white hover:bg-accent-deep"
            >
              Set up AI provider
            </button>
          )}
        </div>
      )}

      {busyAction === 'transcribe' && (
        <div className="flex items-center gap-2.5 text-sm text-ink-soft">
          <Loader2 size={16} className="animate-spin text-accent" />
          <span>
            Transcribing your speech and generating an improved version…
          </span>
        </div>
      )}

      {error && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/30 bg-accent-soft px-3.5 py-2.5 text-xs text-accent-deep">
          <span>{error}</span>
          <div className="flex flex-wrap items-center gap-2">
            {onOpenGeminiSetup &&
              (error.toLowerCase().includes('api key') ||
                error.toLowerCase().includes('ai setup') ||
                error.toLowerCase().includes('model') ||
                error.toLowerCase().includes('quota')) && (
                <button
                  type="button"
                  onClick={onOpenGeminiSetup}
                  className="rounded-full border border-accent/40 bg-surface px-3 py-1.5 font-semibold text-accent-deep hover:bg-cream"
                >
                  Open AI setup
                </button>
              )}
            {audioBlob && !hasCompletedTranscript && (
              <button
                type="button"
                onClick={() =>
                  void runDirectTranscription(backendSessionId, audioBlob)
                }
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-full bg-accent px-3.5 py-1.5 font-semibold text-white hover:bg-accent-deep disabled:opacity-60"
              >
                <RefreshCw size={12} />
                Retry transcription
              </button>
            )}
          </div>
        </div>
      )}

      {historyLoading && !audioBlob && !transcript && (
        <div className="flex items-center gap-2 text-xs text-ink-faint">
          <Loader2 size={14} className="animate-spin" />
          <span>Loading session details…</span>
        </div>
      )}

      {!historyLoading &&
        !audioBlob &&
        !transcript &&
        !analysis &&
        !error && (
          <p className="text-xs italic text-ink-faint">
            No transcript or speech analysis was saved for this session (it may
            still be in progress or was recorded without an AI key).
          </p>
        )}

      {notice && (
        <p className="rounded-xl border border-line bg-cream px-3.5 py-2 text-xs text-ink-soft">
          {notice}
        </p>
      )}

      {/* 1 & 2. Simultaneous Original | AI-improved transcript comparison */}
      {(transcript || hasCompletedTranscript) && (
        <div className="space-y-4 border-b border-line pb-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Original transcript card */}
            <div className="flex flex-col rounded-xl border border-line bg-cream/60 p-4">
              <div className="mb-2.5 flex items-center justify-between gap-2 border-b border-line pb-2 text-xs">
                <span className="font-medium uppercase tracking-[0.14em] text-ink-soft">
                  Original transcript
                </span>
                <div className="flex items-center gap-2 text-ink-faint">
                  {transcript && (
                    <span>{transcript.transcription_status}</span>
                  )}
                  {audioBlob &&
                    !hasCompletedTranscript &&
                    transcript?.transcription_status === 'failed' &&
                    !error && (
                      <button
                        type="button"
                        onClick={() =>
                          void runDirectTranscription(
                            backendSessionId,
                            audioBlob,
                          )
                        }
                        disabled={busyAction !== null}
                        className="inline-flex items-center gap-1 rounded-full bg-accent px-2.5 py-0.5 font-semibold text-white hover:bg-accent-deep disabled:opacity-60"
                      >
                        <RefreshCw size={11} />
                        Retry
                      </button>
                    )}
                </div>
              </div>

              {transcript?.original_text ? (
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                  {transcript.original_text}
                </p>
              ) : (
                <p className="text-xs italic text-ink-faint">
                  Transcript is{' '}
                  {transcript?.transcription_status ?? 'pending'}.
                </p>
              )}
            </div>

            {/* AI-improved transcript card */}
            <div className="flex flex-col rounded-xl border border-line bg-cream/60 p-4">
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.14em] text-ink-soft">
                  <Sparkles size={13} />
                  AI-improved transcript
                </span>

                {hasCompletedTranscript && (
                  <div className="flex items-center gap-1.5">
                    <select
                      value={tone}
                      onChange={(e) => setTone(e.target.value)}
                      aria-label="Improvement tone"
                      className="rounded-full border border-line bg-surface px-2.5 py-1 text-[11px] text-ink focus:outline-none"
                    >
                      {IMPROVEMENT_TONES.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label}
                        </option>
                      ))}
                    </select>

                    <button
                      type="button"
                      onClick={handleGenerateImprovement}
                      disabled={busyAction !== null}
                      className="rounded-full border border-ink/15 bg-surface px-3 py-1 text-[11px] font-semibold text-ink transition-colors hover:border-ink/30 disabled:opacity-60"
                    >
                      {busyAction === 'improve' ? 'Improving…' : 'New version'}
                    </button>
                  </div>
                )}
              </div>

              {!hasCompletedTranscript ? (
                <p className="text-xs italic text-ink-faint">
                  Waiting for completed original transcript…
                </p>
              ) : selectedImprovement ? (
                <div className="space-y-3">
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                    {selectedImprovement.improved_text}
                  </p>

                  {improvements.length > 1 && (
                    <div className="flex flex-wrap items-center gap-1.5 border-t border-line pt-2.5 text-[11px]">
                      <span className="text-ink-faint">Versions:</span>
                      {improvements.map((imp, idx) => (
                        <button
                          key={imp.id}
                          type="button"
                          onClick={() => handleSelectImprovement(imp.id)}
                          disabled={
                            busyAction !== null ||
                            imp.is_selected ||
                            imp.status !== 'completed'
                          }
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 transition-colors ${
                            imp.is_selected
                              ? 'border-accent/50 bg-accent-soft/50 font-semibold text-accent-deep'
                              : 'border-line bg-surface text-ink-soft hover:text-ink'
                          }`}
                        >
                          {imp.is_selected && <Check size={10} />}
                          v{improvements.length - idx} ·{' '}
                          {String(imp.improvement_preferences?.tone ?? 'default')}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-xs italic text-ink-faint">
                  No improved version generated yet. Choose a tone and click
                  “New version”.
                </p>
              )}
            </div>
          </div>

          {/* 2b. Meaningful AI feedback beneath improved transcript */}
          {hasCompletedTranscript && selectedImprovement && (
            <div className="rounded-xl border border-line bg-cream/45 p-4">
              <h3 className="text-xs font-medium uppercase tracking-[0.14em] text-ink-soft">
                What changed in your speech?
              </h3>
              {hasFeedback ? (
                <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <p className="text-xs font-semibold text-ink">
                      What could be improved
                    </p>
                    {couldBeImproved.length > 0 ? (
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-soft">
                        {couldBeImproved.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs italic text-ink-faint">
                        No major issues noted.
                      </p>
                    )}
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-ink">
                      What the improved version does better
                    </p>
                    {whatImproved.length > 0 ? (
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-soft">
                        {whatImproved.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs italic text-ink-faint">
                        No change summary recorded.
                      </p>
                    )}
                  </div>
                </div>
              ) : (
                <p className="mt-2 text-xs italic text-ink-faint">
                  Detailed change notes are not available for this version.
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* 3. Deterministic speech analysis */}
      {hasCompletedTranscript && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.14em] text-ink-soft">
              <BarChart3 size={14} />
              Speech metrics
            </span>
            {!analysis && (
              <button
                type="button"
                onClick={handleAnalyzeSpeech}
                disabled={busyAction !== null}
                className="rounded-full border border-ink/15 bg-cream px-4 py-1.5 text-xs font-semibold text-ink transition-colors hover:border-ink/30 hover:bg-surface disabled:opacity-60"
              >
                {busyAction === 'analyze' ? 'Analyzing…' : 'Analyze speech'}
              </button>
            )}
          </div>

          {analysis && <SpeechMetricsView analysis={analysis} />}
        </div>
      )}
    </div>
  )
}

function statusPillClasses(status?: 'good' | 'watch' | 'improve'): string {
  if (status === 'good') {
    return 'bg-emerald-500/12 text-emerald-700 dark:text-emerald-300'
  }
  if (status === 'improve') {
    return 'bg-accent/15 text-accent-deep'
  }
  return 'bg-amber-500/12 text-amber-700 dark:text-amber-300'
}

function SpeechMetricsView({ analysis }: { analysis: BackendSpeechFeedback }) {
  const dm = analysis.detailed_metrics ?? {}
  const concisenessPct =
    dm.conciseness_pct ??
    (analysis.total_words > 0
      ? Number(
          (
            ((analysis.total_words - analysis.filler_word_count) /
              analysis.total_words) *
            100
          ).toFixed(1),
        )
      : null)
  const vocabPct =
    dm.vocabulary_diversity !== undefined
      ? Math.round(dm.vocabulary_diversity * 100)
      : analysis.total_words > 0
        ? Math.round((analysis.unique_words / analysis.total_words) * 100)
        : null

  const fillerEntries = Object.entries(dm.filler_breakdown ?? {}).sort(
    (a, b) => b[1] - a[1],
  )
  const hedgingEntries = Object.entries(dm.hedging_breakdown ?? {}).sort(
    (a, b) => b[1] - a[1],
  )
  const repeatedWords = dm.top_repeated_words ?? []
  const takeaways = dm.takeaways ?? []

  return (
    <div className="space-y-3">
      {/* Core speaker evaluation metrics */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-line bg-cream/70 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] font-medium text-ink-faint">
              Speaking pace
            </p>
            {dm.pace_assessment && (
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${statusPillClasses(dm.pace_assessment.status)}`}
              >
                {dm.pace_assessment.label}
              </span>
            )}
          </div>
          <p className="mt-1 font-serif text-xl text-ink">
            {analysis.speaking_rate_wpm !== null
              ? `${Math.round(analysis.speaking_rate_wpm)} wpm`
              : '—'}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-soft">
            Target conversational pace: 110–160 WPM
          </p>
        </div>

        <div className="rounded-xl border border-line bg-cream/70 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] font-medium text-ink-faint">
              Clarity &amp; fillers
            </p>
            {dm.filler_assessment && (
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${statusPillClasses(dm.filler_assessment.status)}`}
              >
                {dm.filler_assessment.label}
              </span>
            )}
          </div>
          <p className="mt-1 font-serif text-xl text-ink">
            {concisenessPct !== null ? `${concisenessPct}% clean` : '—'}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-soft">
            {analysis.filler_word_count}{' '}
            {analysis.filler_word_count === 1 ? 'filler' : 'fillers'}
            {analysis.filler_frequency !== null
              ? ` (${Number(analysis.filler_frequency.toFixed(1))} per 100 words)`
              : ''}
          </p>
        </div>

        <div className="rounded-xl border border-line bg-cream/70 p-3.5">
          <p className="text-[11px] font-medium text-ink-faint">
            Vocabulary richness
          </p>
          <p className="mt-1 font-serif text-xl text-ink">
            {vocabPct !== null ? `${vocabPct}% unique` : '—'}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-soft">
            {analysis.unique_words} unique of {analysis.total_words} total words
          </p>
        </div>

        <div className="rounded-xl border border-line bg-cream/70 p-3.5">
          <p className="text-[11px] font-medium text-ink-faint">
            Sentence rhythm
          </p>
          <p className="mt-1 font-serif text-xl text-ink">
            {analysis.average_sentence_length !== null
              ? `${analysis.average_sentence_length} words avg`
              : '—'}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-soft">
            {dm.sentence_stats
              ? `${dm.sentence_count ?? 0} sentences · longest ${dm.sentence_stats.longest_words}w`
              : `${dm.sentence_count ?? '—'} sentences`}
          </p>
        </div>
      </div>

      {/* Word habits: fillers, hedging, repeated words */}
      {(fillerEntries.length > 0 ||
        hedgingEntries.length > 0 ||
        repeatedWords.length > 0) && (
        <div className="rounded-xl border border-line bg-cream/50 p-3.5 space-y-2.5 text-xs">
          {fillerEntries.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-ink">Fillers used:</span>
              {fillerEntries.map(([word, count]) => (
                <span
                  key={word}
                  className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-[11px] text-ink-soft"
                >
                  “{word}” ×{count}
                </span>
              ))}
            </div>
          )}

          {hedgingEntries.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-ink">Hedging / softeners:</span>
              {hedgingEntries.map(([word, count]) => (
                <span
                  key={word}
                  className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-[11px] text-ink-soft"
                >
                  “{word}” ×{count}
                </span>
              ))}
            </div>
          )}

          {repeatedWords.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-ink">Repeated words:</span>
              {repeatedWords.map((item) => (
                <span
                  key={item.word}
                  className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-[11px] text-ink-soft"
                >
                  “{item.word}” ×{item.count}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Actionable takeaways */}
      {takeaways.length > 0 && (
        <div className="rounded-xl border border-line bg-cream/45 p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-soft">
            Key delivery takeaways
          </p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-soft">
            {takeaways.map((tip, i) => (
              <li key={i}>{tip}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
