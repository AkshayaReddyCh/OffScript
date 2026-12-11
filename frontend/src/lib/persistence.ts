import type { ModeId } from '../data/questions'

export type MicStatus = 'pending' | 'recording' | 'denied' | 'unsupported'

export type ResearchSessionStatus =
  | 'researching'
  | 'ready-to-speak'
  | 'speaking'
  | 'completed'

export interface ResearchSessionRecord {
  id: string
  topic: string
  categoryId: string
  researchDurationMinutes: number
  status: ResearchSessionStatus
  createdAt: string
  updatedAt: string
}

export interface ResearchNoteRecord {
  id: string
  researchSessionId: string
  topic: string
  content: string
  createdAt: string
  updatedAt: string
}

export interface SpeakingSessionRecord {
  id: string
  researchSessionId: string | null
  mode: ModeId
  topic: string
  plannedDurationMinutes: number
  actualDurationSeconds: number
  micStatus: MicStatus
  startedAt: string
  endedAt: string
}

/**
 * Persistence boundary for sessions and notes.
 * Currently backed by localStorage; swap the implementation for an API/database client later.
 */
export interface SessionRepository {
  saveResearchSession(record: ResearchSessionRecord): boolean
  getResearchSession(id: string): ResearchSessionRecord | null
  saveResearchNote(record: ResearchNoteRecord): boolean
  getResearchNoteBySessionId(
    researchSessionId: string,
  ): ResearchNoteRecord | null
  saveSpeakingSession(record: SpeakingSessionRecord): boolean
  getSpeakingSessionsByResearchId(
    researchSessionId: string,
  ): SpeakingSessionRecord[]
}

const STORAGE_KEYS = {
  researchSessions: 'offscript:research_sessions',
  researchNotes: 'offscript:research_notes',
  speakingSessions: 'offscript:speaking_sessions',
} as const

function readCollection<T>(key: string): T[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(key)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed) ? (parsed as T[]) : []
  } catch {
    return []
  }
}

function writeCollection<T>(key: string, items: T[]): boolean {
  if (typeof window === 'undefined') return false
  try {
    window.localStorage.setItem(key, JSON.stringify(items))
    return true
  } catch {
    return false
  }
}

function upsertByKey<T>(
  key: string,
  item: T,
  match: (existing: T) => boolean,
): boolean {
  const items = readCollection<T>(key)
  const index = items.findIndex(match)
  if (index >= 0) {
    items[index] = item
  } else {
    items.push(item)
  }
  return writeCollection(key, items)
}

export class LocalStorageSessionRepository implements SessionRepository {
  saveResearchSession(record: ResearchSessionRecord): boolean {
    return upsertByKey(
      STORAGE_KEYS.researchSessions,
      record,
      (existing) => existing.id === record.id,
    )
  }

  getResearchSession(id: string): ResearchSessionRecord | null {
    const sessions = readCollection<ResearchSessionRecord>(
      STORAGE_KEYS.researchSessions,
    )
    return sessions.find((s) => s.id === id) ?? null
  }

  saveResearchNote(record: ResearchNoteRecord): boolean {
    return upsertByKey(
      STORAGE_KEYS.researchNotes,
      record,
      (existing) => existing.researchSessionId === record.researchSessionId,
    )
  }

  getResearchNoteBySessionId(
    researchSessionId: string,
  ): ResearchNoteRecord | null {
    const notes = readCollection<ResearchNoteRecord>(STORAGE_KEYS.researchNotes)
    return (
      notes.find((n) => n.researchSessionId === researchSessionId) ?? null
    )
  }

  saveSpeakingSession(record: SpeakingSessionRecord): boolean {
    return upsertByKey(
      STORAGE_KEYS.speakingSessions,
      record,
      (existing) => existing.id === record.id,
    )
  }

  getSpeakingSessionsByResearchId(
    researchSessionId: string,
  ): SpeakingSessionRecord[] {
    const sessions = readCollection<SpeakingSessionRecord>(
      STORAGE_KEYS.speakingSessions,
    )
    return sessions.filter((s) => s.researchSessionId === researchSessionId)
  }
}

export function createRecordId(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
}

export const sessionStore: SessionRepository = new LocalStorageSessionRepository()
