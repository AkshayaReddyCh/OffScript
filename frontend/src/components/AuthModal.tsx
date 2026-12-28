import { useState, type FormEvent } from 'react'
import { X } from 'lucide-react'
import {
  isAuthConfigured,
  requestPasswordReset,
  signInWithGoogle,
  signInWithPassword,
  signUpWithPassword,
  type AuthSession,
} from '../lib/auth'

interface AuthModalProps {
  initialMode?: 'signin' | 'signup' | 'forgot'
  initialError?: string | null
  onClose: () => void
  onAuthenticated: (session: AuthSession) => void
}

export default function AuthModal({
  initialMode = 'signin',
  initialError = null,
  onClose,
  onAuthenticated,
}: AuthModalProps) {
  const [mode, setMode] = useState<'signin' | 'signup' | 'forgot'>(initialMode)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(initialError)
  const [notice, setNotice] = useState<string | null>(null)

  const configured = isAuthConfigured()

  function switchMode(next: 'signin' | 'signup' | 'forgot') {
    setMode(next)
    setError(null)
    setNotice(null)
  }

  function handleGoogleSignIn() {
    setError(null)
    setNotice(null)
    try {
      signInWithGoogle()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to start Google sign-in.',
      )
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setLoading(true)

    try {
      if (mode === 'forgot') {
        await requestPasswordReset(email.trim())
        setNotice(
          'If an account exists for that email, we’ve sent a password reset link.',
        )
      } else if (mode === 'signin') {
        const session = await signInWithPassword(email.trim(), password)
        onAuthenticated(session)
        onClose()
      } else {
        const res = await signUpWithPassword(email.trim(), password)
        if (res.session) {
          onAuthenticated(res.session)
          onClose()
        } else if (res.confirmationRequired) {
          setNotice(
            'Account created. Check your email to confirm before signing in.',
          )
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.')
    } finally {
      setLoading(false)
    }
  }

  const title =
    mode === 'signin'
      ? 'Sign in'
      : mode === 'signup'
        ? 'Create account'
        : 'Reset password'

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-xs"
    >
      <div className="relative max-h-[90vh] w-full max-w-md overflow-y-auto rounded-2xl border border-line bg-surface p-6 shadow-xl sm:p-7">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-4 top-4 rounded-full p-1.5 text-ink-faint transition-colors hover:bg-line/50 hover:text-ink"
        >
          <X size={18} />
        </button>

        <h2 className="font-serif text-2xl text-ink">{title}</h2>
        <p className="mt-1 text-xs leading-relaxed text-ink-soft">
          {mode === 'forgot'
            ? 'Enter your registered email address and we will send you a link to reset your password.'
            : 'Sign in to automatically transcribe your speech, explore improved versions, and track your speaking progress.'}
        </p>

        {!configured && (
          <p className="mt-4 rounded-xl border border-line bg-cream px-3.5 py-2.5 text-xs text-ink-soft">
            Supabase Auth environment variables (<code>VITE_SUPABASE_URL</code>{' '}
            and <code>VITE_SUPABASE_ANON_KEY</code>) are not configured yet.
          </p>
        )}

        {mode !== 'forgot' && (
          <>
            <button
              type="button"
              disabled={loading || !configured}
              onClick={handleGoogleSignIn}
              className="mt-5 flex w-full items-center justify-center gap-2.5 rounded-full border border-line bg-cream py-2.5 text-sm font-medium text-ink transition-colors hover:border-ink/30 hover:bg-surface disabled:cursor-not-allowed disabled:opacity-60"
            >
              <GoogleIcon />
              Continue with Google
            </button>

            <div className="my-4 flex items-center gap-3 text-[11px] text-ink-faint">
              <div className="h-px flex-1 bg-line" />
              <span>or</span>
              <div className="h-px flex-1 bg-line" />
            </div>
          </>
        )}

        <form
          onSubmit={handleSubmit}
          className={mode === 'forgot' ? 'mt-5 space-y-4' : 'space-y-4'}
        >
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-ink-soft">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-xl border border-line bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
            />
          </div>

          {mode !== 'forgot' && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="block text-xs font-medium text-ink-soft">
                  Password
                </label>
                {mode === 'signin' && (
                  <button
                    type="button"
                    onClick={() => switchMode('forgot')}
                    className="text-xs font-medium text-ink-soft underline-offset-2 hover:text-ink hover:underline"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-line bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
              />
            </div>
          )}

          {error && (
            <p className="text-xs font-medium text-accent">{error}</p>
          )}
          {notice && <p className="text-xs text-ink-soft">{notice}</p>}

          <button
            type="submit"
            disabled={loading || !configured}
            className="w-full rounded-full bg-accent py-3 text-sm font-semibold text-white transition-colors hover:bg-accent-deep disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading
              ? 'Please wait…'
              : mode === 'signin'
                ? 'Sign in'
                : mode === 'signup'
                  ? 'Create account'
                  : 'Send reset link'}
          </button>
        </form>

        <div className="mt-4 text-center text-xs text-ink-soft">
          {mode === 'signin' ? (
            <>
              New to Offscript?{' '}
              <button
                type="button"
                onClick={() => switchMode('signup')}
                className="font-semibold text-ink underline-offset-2 hover:underline"
              >
                Create an account
              </button>
            </>
          ) : mode === 'signup' ? (
            <>
              Already have an account?{' '}
              <button
                type="button"
                onClick={() => switchMode('signin')}
                className="font-semibold text-ink underline-offset-2 hover:underline"
              >
                Sign in
              </button>
            </>
          ) : (
            <>
              Remembered your password?{' '}
              <button
                type="button"
                onClick={() => switchMode('signin')}
                className="font-semibold text-ink underline-offset-2 hover:underline"
              >
                Back to sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function GoogleIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  )
}
