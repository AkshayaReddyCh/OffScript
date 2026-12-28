import { clearAiConfig } from './aiConfig'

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

export type AuthRedirectResult =
  | { kind: 'none' }
  | { kind: 'signed_in'; session: AuthSession }
  | { kind: 'oauth_error'; error: string }
  | { kind: 'recovery'; accessToken?: string; error?: string }

const AUTH_STORAGE_KEY = 'offscript:auth_session'
export const AUTH_EXPIRED_EVENT = 'offscript:auth-expired'

function notifyAuthExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
  }
}

function cleanEnvValue(value: string | undefined): string {
  if (!value) return ''
  let trimmed = value.trim()
  if (
    (trimmed.startsWith('"') && trimmed.endsWith('"')) ||
    (trimmed.startsWith("'") && trimmed.endsWith("'"))
  ) {
    trimmed = trimmed.slice(1, -1).trim()
  }
  return trimmed
}

function getSupabaseConfig(): { url: string; anonKey: string } | null {
  const rawUrl = cleanEnvValue(import.meta.env.VITE_SUPABASE_URL)
  const anonKey = cleanEnvValue(import.meta.env.VITE_SUPABASE_ANON_KEY)
  if (!rawUrl || !anonKey) return null
  try {
    const parsed = new URL(rawUrl)
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') {
      return null
    }
    return { url: parsed.origin, anonKey }
  } catch {
    return null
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
      redirectTo
        ? { email, password, email_redirect_to: redirectTo }
        : { email, password },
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

export function signInWithGoogle(): void {
  const cfg = getSupabaseConfig()
  if (!cfg) {
    throw new Error('Supabase Auth is not configured in frontend environment.')
  }
  const redirectTo =
    typeof window !== 'undefined' ? window.location.origin : ''
  const params = new URLSearchParams({
    provider: 'google',
    redirect_to: redirectTo,
  })
  window.location.assign(`${cfg.url}/auth/v1/authorize?${params.toString()}`)
}

export async function requestPasswordReset(email: string): Promise<void> {
  const cfg = getSupabaseConfig()
  if (!cfg) {
    throw new Error('Supabase Auth is not configured in frontend environment.')
  }
  const redirectTo =
    typeof window !== 'undefined'
      ? `${window.location.origin}/reset-password`
      : ''
  const url = redirectTo
    ? `${cfg.url}/auth/v1/recover?redirect_to=${encodeURIComponent(redirectTo)}`
    : `${cfg.url}/auth/v1/recover`

  const res = await fetch(url, {
    method: 'POST',
    headers: {
      apikey: cfg.anonKey,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ email }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(
      body.error_description ||
        body.msg ||
        body.message ||
        'Unable to send password reset email.',
    )
  }
}

export async function updatePasswordWithRecoveryToken(
  accessToken: string,
  newPassword: string,
): Promise<void> {
  const cfg = getSupabaseConfig()
  if (!cfg) {
    throw new Error('Supabase Auth is not configured in frontend environment.')
  }
  const res = await fetch(`${cfg.url}/auth/v1/user`, {
    method: 'PUT',
    headers: {
      apikey: cfg.anonKey,
      Authorization: `Bearer ${accessToken}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ password: newPassword }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(
      body.error_description ||
        body.msg ||
        body.message ||
        'Unable to update password. Your reset link may have expired.',
    )
  }
}

function formatOAuthError(rawError: string | null, rawDesc: string | null): string {
  const msg = (rawDesc || rawError || '').replace(/\+/g, ' ').trim()
  if (!msg) return 'Authentication could not be completed. Please try again.'
  if (msg.toLowerCase().includes('expired') || msg.toLowerCase().includes('otp_expired')) {
    return 'This link has expired or is no longer valid.'
  }
  return msg
}

export async function consumeAuthRedirectFromUrl(): Promise<AuthRedirectResult> {
  if (typeof window === 'undefined') return { kind: 'none' }

  const hashParams = new URLSearchParams(
    window.location.hash.startsWith('#')
      ? window.location.hash.slice(1)
      : window.location.hash,
  )
  const searchParams = new URLSearchParams(window.location.search)

  const isResetPath = window.location.pathname === '/reset-password'
  const typeParam = hashParams.get('type') || searchParams.get('type')
  const errorParam = hashParams.get('error') || searchParams.get('error')
  const errorDesc =
    hashParams.get('error_description') ||
    searchParams.get('error_description')

  if (errorParam || errorDesc) {
    const cleanPath = isResetPath ? '/reset-password' : window.location.pathname
    window.history.replaceState(null, '', cleanPath)
    const formatted = formatOAuthError(errorParam, errorDesc)
    if (isResetPath || typeParam === 'recovery') {
      return { kind: 'recovery', error: formatted }
    }
    return { kind: 'oauth_error', error: formatted }
  }

  const accessToken = hashParams.get('access_token')
  const refreshToken = hashParams.get('refresh_token') ?? ''
  const expiresInRaw = hashParams.get('expires_in')

  if (accessToken) {
    if (typeParam === 'recovery' || isResetPath) {
      window.history.replaceState(null, '', '/reset-password')
      return { kind: 'recovery', accessToken }
    }

    const cfg = getSupabaseConfig()
    window.history.replaceState(null, '', window.location.pathname)
    if (!cfg) {
      return {
        kind: 'oauth_error',
        error: 'Supabase Auth is not configured in frontend environment.',
      }
    }

    try {
      const userRes = await fetch(`${cfg.url}/auth/v1/user`, {
        headers: {
          apikey: cfg.anonKey,
          Authorization: `Bearer ${accessToken}`,
        },
      })
      if (!userRes.ok) {
        return {
          kind: 'oauth_error',
          error: 'Google sign-in failed while verifying your account.',
        }
      }
      const userBody = await userRes.json()
      if (!userBody?.id) {
        return {
          kind: 'oauth_error',
          error: 'Google sign-in did not return a valid user account.',
        }
      }
      const expiresIn = expiresInRaw ? Number(expiresInRaw) : 3600
      const session = toAuthSession({
        access_token: accessToken,
        refresh_token: refreshToken,
        expires_in: Number.isFinite(expiresIn) ? expiresIn : 3600,
        user: { id: userBody.id, email: userBody.email },
      })
      persistAuthSession(session)
      return { kind: 'signed_in', session }
    } catch {
      return {
        kind: 'oauth_error',
        error: 'Network error completing Google sign-in. Please try again.',
      }
    }
  }

  if (isResetPath) {
    return {
      kind: 'recovery',
      error:
        'This password reset link is invalid or has expired. Please request a new one.',
    }
  }

  return { kind: 'none' }
}

export async function signOut(): Promise<void> {
  const cfg = getSupabaseConfig()
  const current = loadAuthSession()
  persistAuthSession(null)
  clearAiConfig()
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
  clearAiConfig()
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
