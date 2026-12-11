import { useState, type FormEvent } from 'react'
import { X } from 'lucide-react'
import {
  isAuthConfigured,
  signInWithPassword,
  signUpWithPassword,
  type AuthSession,
} from '../lib/auth'

interface AuthModalProps {
  onClose: () => void
  onAuthenticated: (session: AuthSession) => void
}

export default function AuthModal({
  onClose,
  onAuthenticated,
}: AuthModalProps) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const configured = isAuthConfigured()

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setLoading(true)

    try {
      if (mode === 'signin') {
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

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={mode === 'signin' ? 'Sign in to Offscript' : 'Create account'}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-xs"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-line bg-surface p-6 shadow-xl sm:p-7">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-4 top-4 rounded-full p-1.5 text-ink-faint transition-colors hover:bg-line/50 hover:text-ink"
        >
          <X size={18} />
        </button>

        <h2 className="font-serif text-2xl text-ink">
          {mode === 'signin' ? 'Sign in' : 'Create account'}
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-ink-soft">
          Sync sessions, transcripts, and speech metrics to your private
          account.
        </p>

        {!configured && (
          <p className="mt-4 rounded-xl border border-line bg-cream px-3.5 py-2.5 text-xs text-ink-soft">
            Supabase Auth environment variables (<code>VITE_SUPABASE_URL</code>{' '}
            and <code>VITE_SUPABASE_ANON_KEY</code>) are not configured yet.
          </p>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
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

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-ink-soft">
              Password
            </label>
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

          {error && (
            <p className="text-xs font-medium text-accent">{error}</p>
          )}
          {notice && (
            <p className="text-xs text-ink-soft">{notice}</p>
          )}

          <button
            type="submit"
            disabled={loading || !configured}
            className="w-full rounded-full bg-accent py-3 text-sm font-semibold text-white transition-colors hover:bg-accent-deep disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading
              ? 'Please wait…'
              : mode === 'signin'
                ? 'Sign in'
                : 'Create account'}
          </button>
        </form>

        <div className="mt-4 text-center text-xs text-ink-soft">
          {mode === 'signin' ? (
            <>
              New to Offscript?{' '}
              <button
                type="button"
                onClick={() => {
                  setMode('signup')
                  setError(null)
                }}
                className="font-semibold text-ink underline-offset-2 hover:underline"
              >
                Create an account
              </button>
            </>
          ) : (
            <>
              Already have an account?{' '}
              <button
                type="button"
                onClick={() => {
                  setMode('signin')
                  setError(null)
                }}
                className="font-semibold text-ink underline-offset-2 hover:underline"
              >
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
