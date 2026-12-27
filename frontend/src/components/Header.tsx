import { useState } from 'react'
import {
  KeyRound,
  LogOut,
  Moon,
  Sun,
  User,
  Volume2,
  VolumeX,
} from 'lucide-react'
import type { AuthUser } from '../lib/auth'
import { isSoundEnabled, setSoundEnabled } from '../lib/sound'
import type { Theme } from '../lib/theme'

interface HeaderProps {
  theme: Theme
  onToggleTheme: () => void
  activeView?: 'practice' | 'progress' | 'about'
  onNavigate?: (view: 'practice' | 'progress' | 'about') => void
  authUser?: AuthUser | null
  onOpenAuth?: () => void
  onSignOut?: () => void
  geminiReady?: boolean
  onOpenGeminiSetup?: () => void
}

export default function Header({
  theme,
  onToggleTheme,
  activeView = 'practice',
  onNavigate,
  authUser = null,
  onOpenAuth,
  onSignOut,
  geminiReady = false,
  onOpenGeminiSetup,
}: HeaderProps) {
  const [confirmSignOut, setConfirmSignOut] = useState(false)
  const [soundOn, setSoundOn] = useState(isSoundEnabled)

  function toggleSound() {
    const next = !soundOn
    setSoundEnabled(next)
    setSoundOn(next)
  }

  const isDark = theme === 'dark'

  return (
    <header className="flex items-center justify-between px-6 py-4 sm:px-10">
      <div aria-hidden="true" />

      <nav className="hidden items-center gap-8 text-sm text-ink-soft sm:flex">
        <button
          type="button"
          onClick={() => onNavigate?.('practice')}
          className={`transition-colors hover:text-ink ${
            activeView === 'practice' ? 'font-medium text-ink' : ''
          }`}
        >
          Practice
        </button>
        <button
          type="button"
          onClick={() => onNavigate?.('progress')}
          className={`transition-colors hover:text-ink ${
            activeView === 'progress' ? 'font-medium text-ink' : ''
          }`}
        >
          Progress
        </button>
        <button
          type="button"
          onClick={() => onNavigate?.('about')}
          className={`transition-colors hover:text-ink ${
            activeView === 'about' ? 'font-medium text-ink' : ''
          }`}
        >
          About
        </button>
      </nav>

      <div className="flex items-center gap-1">
        {onOpenGeminiSetup && (
          <button
            type="button"
            onClick={onOpenGeminiSetup}
            title={
              geminiReady
                ? 'AI provider verified for this session'
                : 'Configure your AI provider'
            }
            className={`mr-1 inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
              geminiReady
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                : 'border-line bg-surface/70 text-ink-soft hover:text-ink'
            }`}
          >
            <KeyRound size={12} />
            <span className="hidden sm:inline">
              {geminiReady ? 'AI ready' : 'AI setup'}
            </span>
          </button>
        )}

        {authUser ? (
          <button
            type="button"
            onClick={() => setConfirmSignOut(true)}
            title={`Signed in as ${authUser.email} (click to sign out)`}
            className="mr-1 inline-flex items-center gap-1.5 rounded-full border border-line bg-surface/70 px-3 py-1.5 text-xs text-ink-soft transition-colors hover:text-ink"
          >
            <User size={13} />
            <span className="hidden max-w-[9rem] truncate sm:inline">
              {authUser.email}
            </span>
            <LogOut size={12} />
          </button>
        ) : (
          onOpenAuth && (
            <button
              type="button"
              onClick={onOpenAuth}
              className="mr-1 rounded-full border border-line bg-surface/70 px-3.5 py-1.5 text-xs font-medium text-ink-soft transition-colors hover:text-ink"
            >
              Sign in
            </button>
          )
        )}

        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
          aria-pressed={isDark}
          title={isDark ? 'Light mode' : 'Dark mode'}
          className="rounded-full p-2 text-ink-soft transition-colors hover:bg-line/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          {isDark ? (
            <Sun size={18} strokeWidth={1.75} />
          ) : (
            <Moon size={18} strokeWidth={1.75} />
          )}
        </button>

        <button
          type="button"
          onClick={toggleSound}
          aria-label={soundOn ? 'Mute sound' : 'Unmute sound'}
          aria-pressed={!soundOn}
          title={
            soundOn
              ? 'Sound on (click to mute)'
              : 'Sound off (click to unmute)'
          }
          className="rounded-full p-2 text-ink-soft transition-colors hover:bg-line/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          {soundOn ? (
            <Volume2 size={18} strokeWidth={1.75} />
          ) : (
            <VolumeX size={18} strokeWidth={1.75} />
          )}
        </button>
      </div>

      {confirmSignOut && authUser && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm sign out"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-sm rounded-2xl border border-line bg-surface p-6 shadow-xl">
            <h2 className="font-serif text-xl text-ink">Sign out?</h2>
            <p className="mt-2 text-xs leading-relaxed text-ink-soft">
              You’re signed in as{' '}
              <span className="font-medium text-ink">{authUser.email}</span>.
              Signing out will also clear your AI API keys from this browser
              tab.
            </p>
            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmSignOut(false)}
                className="rounded-full border border-line bg-cream px-4 py-2 text-xs font-semibold text-ink transition-colors hover:bg-surface"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  setConfirmSignOut(false)
                  onSignOut?.()
                }}
                className="rounded-full bg-accent px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-deep"
              >
                Sign out
              </button>
            </div>
          </div>
        </div>
      )}
    </header>
  )
}
