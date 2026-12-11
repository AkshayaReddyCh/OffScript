import { useEffect, useRef, useState } from 'react'
import {
  KeyRound,
  LogOut,
  Moon,
  Settings,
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
  activeView?: 'practice' | 'progress'
  onNavigate?: (view: 'practice' | 'progress') => void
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
  const [open, setOpen] = useState(false)
  const [soundOn, setSoundOn] = useState(isSoundEnabled)
  const ref = useRef<HTMLDivElement>(null)

  function toggleSound() {
    const next = !soundOn
    setSoundEnabled(next)
    setSoundOn(next)
  }

  useEffect(() => {
    if (!open) return
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [open])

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
      </nav>

      <div className="flex items-center gap-1">
        {onOpenGeminiSetup && (
          <button
            type="button"
            onClick={onOpenGeminiSetup}
            title={
              geminiReady
                ? 'Gemini API key verified for this session'
                : 'Configure your Gemini API key'
            }
            className={`mr-1 inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
              geminiReady
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                : 'border-line bg-surface/70 text-ink-soft hover:text-ink'
            }`}
          >
            <KeyRound size={12} />
            <span className="hidden sm:inline">
              {geminiReady ? 'Gemini ready' : 'Gemini key'}
            </span>
          </button>
        )}

        {authUser ? (
          <button
            type="button"
            onClick={onSignOut}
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

        <div className="relative" ref={ref}>
          <button
            type="button"
            aria-label="Settings"
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
            className="rounded-full p-2 text-ink-soft transition-colors hover:bg-line/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            <Settings size={18} strokeWidth={1.75} />
          </button>

          {open && (
            <div className="absolute right-0 top-full z-10 mt-2 w-52 rounded-xl border border-line bg-surface/95 p-1.5 shadow-lg backdrop-blur">
              <button
                type="button"
                onClick={toggleSound}
                className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm text-ink transition-colors hover:bg-line/50"
              >
                <span className="inline-flex items-center gap-2">
                  {soundOn ? (
                    <Volume2 size={15} strokeWidth={1.75} />
                  ) : (
                    <VolumeX size={15} strokeWidth={1.75} />
                  )}
                  Sound
                </span>
                <span className="text-xs text-ink-faint">
                  {soundOn ? 'On' : 'Off'}
                </span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
