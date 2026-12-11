import { useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Trash2,
  X,
  XCircle,
} from 'lucide-react'
import { apiClient } from '../lib/api'
import {
  clearGeminiApiKey,
  getGeminiApiKey,
  isGeminiKeyVerified,
  setGeminiApiKey,
} from '../lib/geminiKey'

interface GeminiSetupModalProps {
  isAuthenticated: boolean
  onClose: () => void
  onRequestAuth?: () => void
}

export default function GeminiSetupModal({
  isAuthenticated,
  onClose,
  onRequestAuth,
}: GeminiSetupModalProps) {
  const existingKey = getGeminiApiKey()
  const existingVerified = isGeminiKeyVerified()

  const [editing, setEditing] = useState(!existingKey)
  const [inputKey, setInputKey] = useState(existingKey ?? '')
  const [showKey, setShowKey] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [statusMessage, setStatusMessage] = useState<string | null>(
    existingKey
      ? existingVerified
        ? 'Gemini API key is verified for this browser session.'
        : 'Key saved in this browser session (not verified yet).'
      : null,
  )
  const [statusKind, setStatusKind] = useState<
    'verified' | 'error' | 'neutral'
  >(existingKey ? (existingVerified ? 'verified' : 'neutral') : 'neutral')

  async function handleVerify(e: FormEvent) {
    e.preventDefault()
    const cleaned = inputKey.trim()
    if (!cleaned) {
      setStatusKind('error')
      setStatusMessage('Please enter your Gemini API key.')
      return
    }
    if (!isAuthenticated) {
      setStatusKind('error')
      setStatusMessage('Please sign in first to verify your Gemini API key.')
      return
    }

    setVerifying(true)
    setStatusMessage(null)
    try {
      const res = await apiClient.validateGeminiKey(cleaned)
      if (res.valid) {
        setGeminiApiKey(cleaned, true)
        setEditing(false)
        setStatusKind('verified')
        setStatusMessage(res.message)
      } else {
        setStatusKind('error')
        setStatusMessage(res.message)
      }
    } catch (err) {
      setStatusKind('error')
      setStatusMessage(
        err instanceof Error
          ? err.message
          : 'Unable to verify Gemini API key.',
      )
    } finally {
      setVerifying(false)
    }
  }

  function handleRemove() {
    clearGeminiApiKey()
    setInputKey('')
    setEditing(true)
    setStatusKind('neutral')
    setStatusMessage('Gemini API key removed from this browser session.')
  }

  const hasSavedKey = Boolean(getGeminiApiKey())

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Gemini API setup"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-xs"
    >
      <div className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-line bg-surface p-6 shadow-xl sm:p-7">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-4 top-4 rounded-full p-1.5 text-ink-faint transition-colors hover:bg-line/50 hover:text-ink"
        >
          <X size={18} />
        </button>

        <div className="flex items-center gap-2 text-ink">
          <KeyRound size={18} />
          <h2 className="font-serif text-2xl">Connect your Gemini API key</h2>
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-ink-soft">
          Offscript uses your own Google Gemini API key for speech-to-text
          transcription, improved transcripts, and speech change feedback.
        </p>

        {/* Connection status banner */}
        <div className="mt-4 flex items-center justify-between gap-2 rounded-xl border border-line bg-cream/70 px-3.5 py-2.5 text-xs">
          <span className="inline-flex items-center gap-2 font-medium text-ink">
            {statusKind === 'verified' ? (
              <CheckCircle2 size={15} className="text-emerald-600" />
            ) : statusKind === 'error' ? (
              <XCircle size={15} className="text-accent" />
            ) : (
              <KeyRound size={15} className="text-ink-faint" />
            )}
            {hasSavedKey
              ? isGeminiKeyVerified()
                ? 'Connected & verified'
                : 'Key entered (unverified)'
              : 'Not connected'}
          </span>

          {hasSavedKey && !editing && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setEditing(true)}
                className="font-semibold text-ink hover:underline"
              >
                Change key
              </button>
              <button
                type="button"
                onClick={handleRemove}
                className="inline-flex items-center gap-1 font-semibold text-accent hover:underline"
              >
                <Trash2 size={12} />
                Remove
              </button>
            </div>
          )}
        </div>

        {/* 6-step onboarding instructions */}
        <div className="mt-4 rounded-xl border border-line bg-cream/50 p-4 text-xs text-ink-soft">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-ink">How to get your key</p>
            <a
              href="https://aistudio.google.com/apikey"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-semibold text-accent-deep hover:underline"
            >
              Open Google AI Studio
              <ExternalLink size={12} />
            </a>
          </div>
          <ol className="mt-2 list-decimal space-y-1 pl-4 leading-relaxed">
            <li>Visit Google AI Studio at aistudio.google.com/apikey.</li>
            <li>Sign in with your Google account.</li>
            <li>Create a Gemini API key.</li>
            <li>Copy the key.</li>
            <li>Return to Offscript and paste it below.</li>
            <li>Click Verify API key to test the connection.</li>
          </ol>
        </div>

        {!isAuthenticated && (
          <div className="mt-4 flex items-center justify-between gap-3 rounded-xl border border-line bg-cream px-3.5 py-2.5 text-xs text-ink-soft">
            <span>Sign in to your Offscript account to verify your key.</span>
            {onRequestAuth && (
              <button
                type="button"
                onClick={() => {
                  onClose()
                  onRequestAuth()
                }}
                className="shrink-0 rounded-full bg-ink px-3.5 py-1.5 font-semibold text-cream"
              >
                Sign in
              </button>
            )}
          </div>
        )}

        {editing && (
          <form onSubmit={handleVerify} className="mt-4 space-y-3">
            <div className="space-y-1.5">
              <label
                htmlFor="gemini-api-key-input"
                className="block text-xs font-medium text-ink-soft"
              >
                Gemini API key
              </label>
              <div className="relative flex items-center">
                <input
                  id="gemini-api-key-input"
                  type={showKey ? 'text' : 'password'}
                  value={inputKey}
                  onChange={(e) => setInputKey(e.target.value)}
                  placeholder="AIza..."
                  autoComplete="off"
                  spellCheck={false}
                  className="w-full rounded-xl border border-line bg-cream py-2.5 pl-3.5 pr-10 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowKey((v) => !v)}
                  aria-label={showKey ? 'Hide API key' : 'Show API key'}
                  className="absolute right-2.5 rounded-full p-1 text-ink-faint hover:text-ink"
                >
                  {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="submit"
                disabled={verifying || !isAuthenticated}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-accent py-2.5 text-sm font-semibold text-white transition-colors hover:bg-accent-deep disabled:cursor-not-allowed disabled:opacity-60"
              >
                {verifying && <Loader2 size={15} className="animate-spin" />}
                {verifying ? 'Verifying…' : 'Verify API key'}
              </button>
              {hasSavedKey && (
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  className="rounded-full border border-line bg-cream px-4 py-2.5 text-xs font-semibold text-ink hover:bg-surface"
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}

        {statusMessage && (
          <p
            className={`mt-3 text-xs font-medium ${
              statusKind === 'error'
                ? 'text-accent'
                : statusKind === 'verified'
                  ? 'text-emerald-700 dark:text-emerald-400'
                  : 'text-ink-soft'
            }`}
          >
            {statusMessage}
          </p>
        )}

        <p className="mt-4 border-t border-line pt-3 text-[11px] leading-relaxed text-ink-faint">
          Security &amp; billing: Your key is kept only in this browser tab’s
          session memory (<code>sessionStorage</code>, cleared when you sign out
          or close the tab) and is never saved to Offscript’s database. You are
          responsible for your own Gemini API usage, quotas, and billing.
        </p>
      </div>
    </div>
  )
}
