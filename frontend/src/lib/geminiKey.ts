const GEMINI_KEY_SESSION_STORAGE = 'offscript:gemini_api_key'
const GEMINI_VERIFIED_SESSION_STORAGE = 'offscript:gemini_key_verified'
export const GEMINI_KEY_CHANGED_EVENT = 'offscript:gemini-key-changed'

let inMemoryKey: string | null = null
let inMemoryVerified = false

function readSessionStorage(key: string): string | null {
  if (typeof window === 'undefined') return null
  try {
    return window.sessionStorage.getItem(key)
  } catch {
    return null
  }
}

function writeSessionStorage(key: string, value: string | null): void {
  if (typeof window === 'undefined') return
  try {
    if (value === null) {
      window.sessionStorage.removeItem(key)
    } else {
      window.sessionStorage.setItem(key, value)
    }
  } catch {
    // Ignore storage errors
  }
}

function notifyChanged(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(GEMINI_KEY_CHANGED_EVENT))
  }
}

export function getGeminiApiKey(): string | null {
  if (inMemoryKey) return inMemoryKey
  const stored = readSessionStorage(GEMINI_KEY_SESSION_STORAGE)
  if (stored && stored.trim()) {
    inMemoryKey = stored.trim()
    inMemoryVerified =
      readSessionStorage(GEMINI_VERIFIED_SESSION_STORAGE) === 'true'
    return inMemoryKey
  }
  return null
}

export function isGeminiKeyVerified(): boolean {
  if (!getGeminiApiKey()) return false
  return (
    inMemoryVerified ||
    readSessionStorage(GEMINI_VERIFIED_SESSION_STORAGE) === 'true'
  )
}

export function setGeminiApiKey(key: string, verified: boolean): void {
  const cleaned = key.trim()
  if (!cleaned) {
    clearGeminiApiKey()
    return
  }
  inMemoryKey = cleaned
  inMemoryVerified = verified
  writeSessionStorage(GEMINI_KEY_SESSION_STORAGE, cleaned)
  writeSessionStorage(
    GEMINI_VERIFIED_SESSION_STORAGE,
    verified ? 'true' : 'false',
  )
  notifyChanged()
}

export function clearGeminiApiKey(): void {
  inMemoryKey = null
  inMemoryVerified = false
  writeSessionStorage(GEMINI_KEY_SESSION_STORAGE, null)
  writeSessionStorage(GEMINI_VERIFIED_SESSION_STORAGE, null)
  notifyChanged()
}
