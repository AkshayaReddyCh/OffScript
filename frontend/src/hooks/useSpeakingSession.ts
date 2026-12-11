import { useCallback, useEffect, useRef, useState } from 'react'
import type { MicStatus } from '../lib/persistence'

export type SpeakingEndReason = 'timer' | 'manual'

export interface SpeakingCompletionResult {
  actualDurationSeconds: number
  micStatus: MicStatus
  startedAt: string
  endedAt: string
  reason: SpeakingEndReason
}

interface UseSpeakingSessionOptions {
  durationMinutes: number
  onComplete?: (result: SpeakingCompletionResult) => void
}

export function useSpeakingSession({
  durationMinutes,
  onComplete,
}: UseSpeakingSessionOptions) {
  const totalSeconds = Math.max(1, durationMinutes) * 60
  const [secondsLeft, setSecondsLeft] = useState(totalSeconds)
  const [finished, setFinished] = useState(false)
  const [endReason, setEndReason] = useState<SpeakingEndReason | null>(null)
  const [micStatus, setMicStatus] = useState<MicStatus>('pending')
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null)

  const streamRef = useRef<MediaStream | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const unmountedRef = useRef(false)
  const finishedRef = useRef(false)
  const startedAtMsRef = useRef<number>(0)
  const startedAtIsoRef = useRef<string>('')
  const micStatusRef = useRef<MicStatus>('pending')
  const onCompleteRef = useRef(onComplete)

  useEffect(() => {
    onCompleteRef.current = onComplete
  }, [onComplete])

  const updateMicStatus = useCallback((next: MicStatus) => {
    micStatusRef.current = next
    setMicStatus(next)
  }, [])

  const stopMic = useCallback(() => {
    const recorder = recorderRef.current
    if (recorder && recorder.state !== 'inactive') {
      try {
        recorder.stop()
      } catch {
        // already stopped
      }
    }
    recorderRef.current = null
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
  }, [])

  const finishSession = useCallback(
    (reason: SpeakingEndReason) => {
      if (finishedRef.current) return
      finishedRef.current = true
      stopMic()
      setEndReason(reason)
      setFinished(true)

      const nowMs = Date.now()
      const startedMs = startedAtMsRef.current || nowMs
      const elapsedSeconds = Math.min(
        totalSeconds,
        Math.max(0, Math.round((nowMs - startedMs) / 1000)),
      )

      onCompleteRef.current?.({
        actualDurationSeconds:
          reason === 'timer' ? totalSeconds : elapsedSeconds,
        micStatus: micStatusRef.current,
        startedAt: startedAtIsoRef.current || new Date(nowMs).toISOString(),
        endedAt: new Date(nowMs).toISOString(),
        reason,
      })
    },
    [stopMic, totalSeconds],
  )

  const endSession = useCallback(() => {
    finishSession('manual')
  }, [finishSession])

  // Countdown — anchored to a wall-clock end time to avoid drift
  useEffect(() => {
    const now = Date.now()
    startedAtMsRef.current = now
    startedAtIsoRef.current = new Date(now).toISOString()
    const endAt = now + totalSeconds * 1000

    const id = setInterval(() => {
      const left = Math.max(0, Math.ceil((endAt - Date.now()) / 1000))
      setSecondsLeft(left)
      if (left <= 0) {
        clearInterval(id)
        finishSession('timer')
      }
    }, 250)

    return () => clearInterval(id)
  }, [totalSeconds, finishSession])

  // Microphone capture via MediaRecorder (collecting audio chunks)
  useEffect(() => {
    let cancelled = false
    unmountedRef.current = false
    chunksRef.current = []

    async function initMic() {
      if (
        !navigator.mediaDevices?.getUserMedia ||
        typeof MediaRecorder === 'undefined'
      ) {
        updateMicStatus('unsupported')
        return
      }

      let acquiredStream: MediaStream | null = null
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        })
        acquiredStream = stream
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop())
          return
        }
        streamRef.current = stream
        const recorder = new MediaRecorder(stream)
        recorder.ondataavailable = (event: BlobEvent) => {
          if (event.data && event.data.size > 0) {
            chunksRef.current.push(event.data)
          }
        }
        recorder.onstop = () => {
          if (unmountedRef.current || cancelled) return
          if (chunksRef.current.length > 0) {
            const blob = new Blob(chunksRef.current, {
              type: recorder.mimeType || 'audio/webm',
            })
            setAudioBlob(blob)
          }
        }
        recorderRef.current = recorder
        recorder.start(1000)
        updateMicStatus('recording')
      } catch {
        acquiredStream?.getTracks().forEach((t) => t.stop())
        if (streamRef.current === acquiredStream) {
          streamRef.current = null
        }
        if (!cancelled) updateMicStatus('denied')
      }
    }

    void initMic()

    return () => {
      cancelled = true
      unmountedRef.current = true
      stopMic()
    }
  }, [stopMic, updateMicStatus])

  return {
    totalSeconds,
    secondsLeft,
    finished,
    endReason,
    micStatus,
    audioBlob,
    endSession,
  }
}
