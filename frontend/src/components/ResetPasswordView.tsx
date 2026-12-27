import { useState, type FormEvent } from 'react'
import { CheckCircle2, KeyRound } from 'lucide-react'
import { updatePasswordWithRecoveryToken } from '../lib/auth'

interface ResetPasswordViewProps {
  accessToken?: string
  initialError?: string
  onDone: (openSignIn: boolean, openForgot?: boolean) => void
}

export default function ResetPasswordView({
  accessToken,
  initialError,
  onDone,
}: ResetPasswordViewProps) {
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(initialError ?? null)
  const [succeeded, setSucceeded] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)

    if (!accessToken) {
      setError(
        'This password reset link is invalid or has expired. Please request a new one.',
      )
      return
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.')
      return
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setLoading(true)
    try {
      await updatePasswordWithRecoveryToken(accessToken, password)
      setSucceeded(true)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to update password. Please request a new reset link.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-6 shadow-xl sm:p-7">
        <div className="flex items-center gap-2 text-ink">
          <KeyRound size={18} />
          <h1 className="font-serif text-2xl">Set a new password</h1>
        </div>

        {succeeded ? (
          <div className="mt-4 space-y-4">
            <div className="flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs text-emerald-700 dark:text-emerald-300">
              <CheckCircle2 size={16} className="mt-0.5 shrink-0" />
              <span>
                Your password has been updated. You can now sign in with your
                new password.
              </span>
            </div>
            <button
              type="button"
              onClick={() => onDone(true)}
              className="w-full rounded-full bg-accent py-3 text-sm font-semibold text-white transition-colors hover:bg-accent-deep"
            >
              Sign in
            </button>
          </div>
        ) : !accessToken ? (
          <div className="mt-4 space-y-4">
            <p className="text-xs leading-relaxed text-accent">
              {error ||
                'This password reset link is invalid or has expired. Please request a new one.'}
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              <button
                type="button"
                onClick={() => onDone(true, true)}
                className="flex-1 rounded-full bg-accent py-2.5 text-xs font-semibold text-white transition-colors hover:bg-accent-deep"
              >
                Request new link
              </button>
              <button
                type="button"
                onClick={() => onDone(false)}
                className="flex-1 rounded-full border border-line bg-cream py-2.5 text-xs font-semibold text-ink hover:bg-surface"
              >
                Back to Offscript
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <p className="text-xs leading-relaxed text-ink-soft">
              Enter and confirm your new password below.
            </p>

            <div className="space-y-1.5">
              <label
                htmlFor="new-password"
                className="block text-xs font-medium text-ink-soft"
              >
                New password
              </label>
              <input
                id="new-password"
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-line bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="confirm-new-password"
                className="block text-xs font-medium text-ink-soft"
              >
                Confirm new password
              </label>
              <input
                id="confirm-new-password"
                type="password"
                required
                minLength={6}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-line bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
              />
            </div>

            {error && <p className="text-xs font-medium text-accent">{error}</p>}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-full bg-accent py-3 text-sm font-semibold text-white transition-colors hover:bg-accent-deep disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Updating…' : 'Update password'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
