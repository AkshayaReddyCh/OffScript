import type { ModeId } from '../data/questions'
import { getAiRequestHeaders, type ProviderInfo } from './aiConfig'
import {
  clearExpiredAuthSession,
  getValidAccessToken,
  refreshAccessToken,
} from './auth'

export type BackendMode = 'off_the_cuff' | 'deep_research'
export type BackendSpeakingStatus =
  | 'in_progress'
  | 'completed'
  | 'cancelled'
  | 'failed'
export type BackendResearchStatus =
  | 'researching'
  | 'ready_to_speak'
  | 'speaking'
  | 'completed'
  | 'abandoned'
export type TranscriptionStatus =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'failed'

export interface BackendSpeakingSession {
  id: string
  user_id: string
  research_session_id: string | null
  mode: BackendMode
  topic: string
  planned_duration_minutes: number
  actual_duration_seconds: number
  status: BackendSpeakingStatus
  started_at: string
  ended_at: string | null
  created_at: string
  updated_at: string
}

export interface BackendResearchSession {
  id: string
  user_id: string
  topic: string
  category_id: string
  research_duration_minutes: number
  actual_research_duration_seconds: number
  status: BackendResearchStatus
  created_at: string
  updated_at: string
}

export interface BackendResearchNote {
  id: string
  research_session_id: string
  user_id: string
  content: string
  created_at: string
  updated_at: string
}

export interface RecordingUploadResult {
  retained: boolean
  recording: {
    id: string
    storage_path: string
    mime_type: string
    file_size_bytes: number
    duration_seconds: number
  } | null
  temp_storage_path: string | null
  file_size_bytes: number
  mime_type: string
  duration_seconds: number
}

export interface BackendTranscript {
  id: string
  speaking_session_id: string
  user_id: string
  original_text: string | null
  transcription_status: TranscriptionStatus
  transcription_provider: string | null
  error_message: string | null
  attempt_count: number
  processed_at: string | null
  created_at: string
  updated_at: string
}

export interface ImprovementFeedback {
  could_be_improved?: string[]
  what_improved?: string[]
}

export interface BackendImprovement {
  id: string
  transcript_id: string
  user_id: string
  improved_text: string | null
  improvement_preferences: {
    tone?: string
    feedback?: ImprovementFeedback
  } & Record<string, unknown>
  status: TranscriptionStatus
  provider: string | null
  model: string | null
  prompt_version: string | null
  error_message: string | null
  is_selected: boolean
  created_at: string
  updated_at: string
}

export interface TranscriptPipelineResponse {
  transcript: BackendTranscript
  improvement: BackendImprovement | null
  improvement_error: string | null
}

export interface BackendSpeechFeedback {
  id: string
  speaking_session_id: string
  user_id: string
  transcript_hash: string
  total_words: number
  unique_words: number
  filler_word_count: number
  filler_frequency: number | null
  speaking_rate_wpm: number | null
  active_speaking_rate_wpm: number | null
  average_sentence_length: number | null
  pause_count: number | null
  total_pause_duration_seconds: number | null
  detailed_metrics: {
    sentence_count?: number
    vocabulary_diversity?: number
    conciseness_pct?: number | null
    filler_breakdown?: Record<string, number>
    hedging_count?: number
    hedging_breakdown?: Record<string, number>
    top_repeated_words?: Array<{ word: string; count: number }>
    pace_assessment?: {
      label: string
      status: 'good' | 'watch' | 'improve'
      note: string
    } | null
    filler_assessment?: {
      label: string
      status: 'good' | 'watch' | 'improve'
    } | null
    sentence_stats?: {
      shortest_words: number
      longest_words: number
      long_sentences_over_30_words: number
    }
    takeaways?: string[]
  }
  analysis_version: string
  analyzed_at: string
}

export interface HeatmapDay {
  date: string
  count: number
  duration_seconds: number
}

export interface SessionMetricPoint {
  speaking_session_id: string
  topic: string
  mode: BackendMode
  started_at: string
  actual_duration_seconds: number
  total_words: number
  filler_word_count: number
  non_filler_words: number
  filler_frequency: number | null
  speaking_rate_wpm: number | null
}

export interface ProgressSummary {
  current_streak_days: number
  longest_streak_days: number
  total_completed_speaking_sessions: number
  total_speaking_duration_seconds: number
  total_words_spoken: number
  heatmap: HeatmapDay[]
  session_metrics: SessionMetricPoint[]
}

export function toBackendMode(mode: ModeId): BackendMode {
  return mode === 'deep-research' ? 'deep_research' : 'off_the_cuff'
}

function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL?.trim()
  return (raw || 'http://127.0.0.1:8000').replace(/\/+$/, '')
}

async function performFetch(
  url: string,
  options: RequestInit,
  token: string,
): Promise<Response> {
  const headers = new Headers(options.headers)
  headers.set('Authorization', `Bearer ${token}`)
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json')
  }

  try {
    return await fetch(url, {
      ...options,
      headers,
    })
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Network error'
    throw new Error(
      `Unable to reach the Offscript API at ${getApiBaseUrl()} (${message}).`,
    )
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = await getValidAccessToken()
  if (!token) {
    throw new Error('Authentication required. Please sign in.')
  }

  const url = `${getApiBaseUrl()}${path}`
  let res = await performFetch(url, options, token)

  if (res.status === 401) {
    const refreshedToken = await refreshAccessToken()
    if (!refreshedToken) {
      clearExpiredAuthSession()
      throw new Error('Your session expired. Please sign in again.')
    }
    res = await performFetch(url, options, refreshedToken)
    if (res.status === 401) {
      clearExpiredAuthSession()
      throw new Error('Invalid or expired authentication token. Please sign in again.')
    }
  }

  if (res.status === 204) {
    return undefined as T
  }

  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail =
      typeof data.detail === 'string'
        ? data.detail
        : `Request failed (${res.status})`
    throw new Error(detail)
  }
  return data as T
}

export const apiClient = {
  createSpeakingSession(payload: {
    mode: BackendMode
    topic: string
    planned_duration_minutes: number
    research_session_id?: string | null
    started_at?: string
  }): Promise<BackendSpeakingSession> {
    return apiRequest('/api/v1/speaking-sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  listSpeakingSessions(
    limit = 20,
    offset = 0,
  ): Promise<{
    items: BackendSpeakingSession[]
    total: number
    limit: number
    offset: number
  }> {
    return apiRequest(
      `/api/v1/speaking-sessions?limit=${limit}&offset=${offset}`,
    )
  },

  updateSpeakingSession(
    sessionId: string,
    payload: {
      status?: BackendSpeakingStatus
      actual_duration_seconds?: number
      ended_at?: string
    },
  ): Promise<BackendSpeakingSession> {
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  deleteSpeakingSession(sessionId: string): Promise<void> {
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}`, {
      method: 'DELETE',
    })
  },

  createResearchSession(payload: {
    topic: string
    category_id: string
    research_duration_minutes: number
  }): Promise<BackendResearchSession> {
    return apiRequest('/api/v1/research-sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  listResearchSessions(
    limit = 20,
    offset = 0,
  ): Promise<{
    items: BackendResearchSession[]
    total: number
    limit: number
    offset: number
  }> {
    return apiRequest(
      `/api/v1/research-sessions?limit=${limit}&offset=${offset}`,
    )
  },

  updateResearchSession(
    sessionId: string,
    payload: {
      status?: BackendResearchStatus
      actual_research_duration_seconds?: number
    },
  ): Promise<BackendResearchSession> {
    return apiRequest(`/api/v1/research-sessions/${sessionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  deleteResearchSession(sessionId: string): Promise<void> {
    return apiRequest(`/api/v1/research-sessions/${sessionId}`, {
      method: 'DELETE',
    })
  },

  getResearchNotes(sessionId: string): Promise<BackendResearchNote> {
    return apiRequest(`/api/v1/research-sessions/${sessionId}/notes`)
  },

  upsertResearchNotes(
    sessionId: string,
    content: string,
  ): Promise<BackendResearchNote> {
    return apiRequest(`/api/v1/research-sessions/${sessionId}/notes`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    })
  },

  uploadRecording(
    sessionId: string,
    blob: Blob,
    durationSeconds: number,
    retainRecording: boolean,
    consented: boolean,
  ): Promise<RecordingUploadResult> {
    const form = new FormData()
    form.append('file', blob, 'recording.webm')
    form.append('duration_seconds', String(durationSeconds))
    form.append('retain_recording', String(retainRecording))
    form.append('consented', String(consented))
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/recording`, {
      method: 'POST',
      body: form,
    })
  },

  async fetchRecordingBlob(sessionId: string): Promise<Blob | null> {
    const token = await getValidAccessToken()
    if (!token) {
      throw new Error('Authentication required. Please sign in.')
    }

    const url = `${getApiBaseUrl()}/api/v1/speaking-sessions/${sessionId}/recording/stream`
    let res = await performFetch(url, { method: 'GET' }, token)

    if (res.status === 401) {
      const refreshedToken = await refreshAccessToken()
      if (!refreshedToken) {
        clearExpiredAuthSession()
        throw new Error('Your session expired. Please sign in again.')
      }
      res = await performFetch(url, { method: 'GET' }, refreshedToken)
      if (res.status === 401) {
        clearExpiredAuthSession()
        throw new Error(
          'Invalid or expired authentication token. Please sign in again.',
        )
      }
    }

    if (res.status === 404) {
      return null
    }
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      const detail =
        typeof data?.detail === 'string'
          ? data.detail
          : 'Unable to load recording.'
      throw new Error(detail)
    }

    return res.blob()
  },

  transcribeAudioDirect(
    sessionId: string,
    blob: Blob,
  ): Promise<TranscriptPipelineResponse> {
    const form = new FormData()
    form.append('file', blob, 'recording.webm')
    const aiHeaders = getAiRequestHeaders()
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/transcribe-audio`, {
      method: 'POST',
      headers: Object.keys(aiHeaders).length ? aiHeaders : undefined,
      body: form,
    })
  },

  transcribeSpeakingSession(
    sessionId: string,
    payload: {
      storage_path: string
      mime_type: string
      retain_recording: boolean
    },
  ): Promise<BackendTranscript> {
    const aiHeaders = getAiRequestHeaders()
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/transcribe`, {
      method: 'POST',
      headers: Object.keys(aiHeaders).length ? aiHeaders : undefined,
      body: JSON.stringify(payload),
    })
  },

  getTranscript(sessionId: string): Promise<BackendTranscript> {
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/transcript`)
  },

  listImprovements(
    sessionId: string,
  ): Promise<{ items: BackendImprovement[] }> {
    return apiRequest(
      `/api/v1/speaking-sessions/${sessionId}/transcript/improvements`,
    )
  },

  generateImprovement(
    sessionId: string,
    preferences: Record<string, unknown>,
    isSelected = true,
  ): Promise<BackendImprovement> {
    const aiHeaders = getAiRequestHeaders()
    return apiRequest(
      `/api/v1/speaking-sessions/${sessionId}/transcript/improvements/generate`,
      {
        method: 'POST',
        headers: Object.keys(aiHeaders).length ? aiHeaders : undefined,
        body: JSON.stringify({
          improvement_preferences: preferences,
          is_selected: isSelected,
        }),
      },
    )
  },

  selectImprovement(improvementId: string): Promise<BackendImprovement> {
    return apiRequest(`/api/v1/transcript-improvements/${improvementId}/select`, {
      method: 'PATCH',
    })
  },

  analyzeSpeakingSession(sessionId: string): Promise<BackendSpeechFeedback> {
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/analysis`, {
      method: 'POST',
      body: JSON.stringify({}),
    })
  },

  getSpeechAnalysis(sessionId: string): Promise<BackendSpeechFeedback> {
    return apiRequest(`/api/v1/speaking-sessions/${sessionId}/analysis`)
  },

  getProgressSummary(): Promise<ProgressSummary> {
    return apiRequest('/api/v1/progress/summary')
  },

  listAiProviders(): Promise<{ providers: ProviderInfo[] }> {
    return apiRequest('/api/v1/ai/providers')
  },

  validateAiKey(params: {
    capability: 'stt' | 'llm'
    provider: string
    model?: string
    base_url?: string
    apiKey: string
  }): Promise<{
    valid: boolean
    message: string
    provider: string
    model: string
  }> {
    return apiRequest('/api/v1/ai/validate', {
      method: 'POST',
      headers: { 'X-AI-Api-Key': params.apiKey },
      body: JSON.stringify({
        capability: params.capability,
        provider: params.provider,
        model: params.model,
        base_url: params.base_url,
      }),
    })
  },

  validateGeminiKey(
    apiKey: string,
  ): Promise<{ valid: boolean; message: string }> {
    return apiRequest('/api/v1/gemini/validate', {
      method: 'POST',
      headers: { 'X-Gemini-Api-Key': apiKey },
    })
  },
}
