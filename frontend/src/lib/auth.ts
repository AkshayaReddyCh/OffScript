import { clearGeminiApiKey } from './geminiKey'

export interface AuthUser {
  id: string
  email: string
}

export interface AuthSession {
  accessToken: string
  refreshToken: string
  expiresAt: number
  user: AuthUser
}

const AUTH_STORAGE_KEY = 'offscript:auth_session'
export const AUTH_EXPIRED_EVENT = 'offscript:auth-expired'

function notifyAuthExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
  }
}

function getSupabaseConfig(): { url: string; anonKey: string } | null {
  const rawUrl = import.meta.env.VITE_SUPABASE_URL?.trim()
  const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim()
  if (!rawUrl || !anonKey) return null
  try {
    const parsed = new URL(rawUrl)
    return { url: parsed.origin, anonKey }
  } catch {
    return { url: rawUrl.replace(/\/+$/, ''), anonKey }
  }
}

export function isAuthConfigured(): boolean {
  return getSupabaseConfig() !== null
}

export function loadAuthSession(): AuthSession | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(AUTH_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as AuthSession
    if (!parsed?.accessToken || !parsed?.user?.id) return null
    return parsed
  } catch {
    return null
  }
}

function persistAuthSession(session: AuthSession | null): void {
  if (typeof window === 'undefined') return
  try {
    if (session === null) {
      window.localStorage.removeItem(AUTH_STORAGE_KEY)
    } else {
      window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session))
    }
  } catch {
    // Ignore storage errors
  }
}

function toAuthSession(data: {
  access_token: string
  refresh_token: string
  expires_in?: number
  user: { id: string; email?: string }
}): AuthSession {
  const expiresIn = typeof data.expires_in === 'number' ? data.expires_in : 3600
  return {
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    expiresAt: Date.now() + expiresIn * 1000,
    user: {
      id: data.user.id,
      email: data.user.email ?? '',
    },
  }
}

export async function signInWithPassword(
  email: string,
  password: string,
): Promise<AuthSession> {
  const cfg = getSupabaseConfig()
  if (!cfg) {
    throw new Error('Supabase Auth is not configured in frontend environment.')
  }
  const res = await fetch(`${cfg.url}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: {
      apikey: cfg.anonKey,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ email, password }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok || !body.access_token || !body.user) {
    throw new Error(
      body.error_description ||
        body.msg ||
        body.message ||
        'Invalid email or password.',
    )
  }
  const session = toAuthSession(body)
  persistAuthSession(session)
  return session
}

export async function signUpWithPassword(
  email: string,
  password: string,
): Promise<{ session: AuthSession | null; confirmationRequired: boolean }> {
  const cfg = getSupabaseConfig()
  if (!cfg) {
    throw new Error('Supabase Auth is not configured in frontend environment.')
  }
  const redirectTo =
    typeof window !== 'undefined' ? window.location.origin : undefined
  const res = await fetch(`${cfg.url}/auth/v1/signup`, {
    method: 'POST',
    headers: {
      apikey: cfg.anonKey,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(
      redirectTo ? { email, password, email_redirect_to: redirectTo } : { email, password },
    ),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(
      body.error_description ||
        body.msg ||
        body.message ||
        'Unable to create account.',
    )
  }
  if (body.access_token && body.user) {
    const session = toAuthSession(body)
    persistAuthSession(session)
    return { session, confirmationRequired: false }
  }
  return { session: null, confirmationRequired: true }
}

export async function signOut(): Promise<void> {
  const cfg = getSupabaseConfig()
  const current = loadAuthSession()
  persistAuthSession(null)
  clearGeminiApiKey()
  if (!cfg || !current) return
  try {
    await fetch(`${cfg.url}/auth/v1/logout`, {
      method: 'POST',
      headers: {
        apikey: cfg.anonKey,
        Authorization: `Bearer ${current.accessToken}`,
      },
    })
  } catch {
    // Best-effort logout
  }
}

export async function refreshAccessToken(): Promise<string | null> {
  const current = loadAuthSession()
  if (!current) return null
  const cfg = getSupabaseConfig()
  if (!cfg || !current.refreshToken) {
    persistAuthSession(null)
    notifyAuthExpired()
    return null
  }
  try {
    const res = await fetch(
      `${cfg.url}/auth/v1/token?grant_type=refresh_token`,
      {
        method: 'POST',
        headers: {
          apikey: cfg.anonKey,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ refresh_token: current.refreshToken }),
      },
    )
    if (!res.ok) {
      persistAuthSession(null)
      notifyAuthExpired()
      return null
    }
    const body = await res.json()
    if (!body.access_token || !body.user) {
      persistAuthSession(null)
      notifyAuthExpired()
      return null
    }
    const refreshed = toAuthSession(body)
    persistAuthSession(refreshed)
    return refreshed.accessToken
  } catch {
    return null
  }
}

export function clearExpiredAuthSession(): void {
  persistAuthSession(null)
  clearGeminiApiKey()
  notifyAuthExpired()
}

export async function getValidAccessToken(): Promise<string | null> {
  const current = loadAuthSession()
  if (!current) return null
  if (Date.now() < current.expiresAt - 30_000) {
    return current.accessToken
  }
  return refreshAccessToken()
}
