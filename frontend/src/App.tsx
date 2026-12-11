import { useEffect, useState } from 'react'
import AuthModal from './components/AuthModal'
import DeepResearchSession from './components/DeepResearchSession'
import GeminiSetupModal from './components/GeminiSetupModal'
import Header from './components/Header'
import ProgressView from './components/ProgressView'
import SpeakingSession from './components/SpeakingSession'
import TopicArea from './components/TopicArea'
import {
  CategorySelector,
  DurationSelector,
  ModeSelector,
} from './components/Selectors'
import type { ModeId } from './data/questions'
import {
  AUTH_EXPIRED_EVENT,
  loadAuthSession,
  signOut,
  type AuthSession,
} from './lib/auth'
import {
  GEMINI_KEY_CHANGED_EVENT,
  isGeminiKeyVerified,
} from './lib/geminiKey'
import { createRecordId, sessionStore } from './lib/persistence'
import {
  applyTheme,
  getInitialTheme,
  saveTheme,
  type Theme,
} from './lib/theme'

type ActiveSession =
  | {
      mode: 'off-the-cuff'
      topic: string
      durationMinutes: number
    }
  | {
      mode: 'deep-research'
      topic: string
      categoryId: string
      researchDurationMinutes: number
    }

export default function App() {
  const [theme, setTheme] = useState<Theme>(getInitialTheme)
  const [mode, setMode] = useState<ModeId>('off-the-cuff')
  const [categoryId, setCategoryId] = useState('general')
  const [activeView, setActiveView] = useState<'practice' | 'progress'>(
    'practice',
  )
  const [authSession, setAuthSession] = useState<AuthSession | null>(
    loadAuthSession,
  )
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [geminiModalOpen, setGeminiModalOpen] = useState(false)
  const [geminiReady, setGeminiReady] = useState<boolean>(() =>
    isGeminiKeyVerified(),
  )

  // Independent duration settings preserved across mode switches
  const [offTheCuffDuration, setOffTheCuffDuration] = useState(1)
  const [researchDuration, setResearchDuration] = useState(10)
  const [researchSpeakingDuration, setResearchSpeakingDuration] = useState(1)

  const [session, setSession] = useState<ActiveSession | null>(null)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  useEffect(() => {
    const onExpired = () => {
      setAuthSession(null)
    }
    const onGeminiChanged = () => {
      setGeminiReady(isGeminiKeyVerified())
    }
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired)
    window.addEventListener(GEMINI_KEY_CHANGED_EVENT, onGeminiChanged)
    return () => {
      window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired)
      window.removeEventListener(GEMINI_KEY_CHANGED_EVENT, onGeminiChanged)
    }
  }, [])

  function handleToggleTheme() {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    saveTheme(next)
  }

  async function handleSignOut() {
    await signOut()
    setAuthSession(null)
  }

  const isAuthenticated = authSession !== null

  if (session?.mode === 'off-the-cuff') {
    return (
      <>
        <SpeakingSession
          topic={session.topic}
          durationMinutes={session.durationMinutes}
          onExit={() => setSession(null)}
          isAuthenticated={isAuthenticated}
          onRequestAuth={() => setAuthModalOpen(true)}
          onOpenGeminiSetup={() => setGeminiModalOpen(true)}
          onComplete={(result) => {
            sessionStore.saveSpeakingSession({
              id: createRecordId('spk'),
              researchSessionId: null,
              mode: 'off-the-cuff',
              topic: session.topic,
              plannedDurationMinutes: session.durationMinutes,
              actualDurationSeconds: result.actualDurationSeconds,
              micStatus: result.micStatus,
              startedAt: result.startedAt,
              endedAt: result.endedAt,
            })
          }}
        />
        {authModalOpen && (
          <AuthModal
            onClose={() => setAuthModalOpen(false)}
            onAuthenticated={setAuthSession}
          />
        )}
        {geminiModalOpen && (
          <GeminiSetupModal
            isAuthenticated={isAuthenticated}
            onClose={() => setGeminiModalOpen(false)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}
      </>
    )
  }

  if (session?.mode === 'deep-research') {
    return (
      <>
        <DeepResearchSession
          topic={session.topic}
          categoryId={session.categoryId}
          researchDurationMinutes={session.researchDurationMinutes}
          speakingDurationMinutes={researchSpeakingDuration}
          onSpeakingDurationChange={setResearchSpeakingDuration}
          onExit={() => setSession(null)}
          isAuthenticated={isAuthenticated}
          onRequestAuth={() => setAuthModalOpen(true)}
          onOpenGeminiSetup={() => setGeminiModalOpen(true)}
        />
        {authModalOpen && (
          <AuthModal
            onClose={() => setAuthModalOpen(false)}
            onAuthenticated={setAuthSession}
          />
        )}
        {geminiModalOpen && (
          <GeminiSetupModal
            isAuthenticated={isAuthenticated}
            onClose={() => setGeminiModalOpen(false)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}
      </>
    )
  }

  const activeDuration =
    mode === 'off-the-cuff' ? offTheCuffDuration : researchDuration

  function handleStart(topic: string) {
    if (mode === 'off-the-cuff') {
      setSession({
        mode: 'off-the-cuff',
        topic,
        durationMinutes: offTheCuffDuration,
      })
      return
    }
    setSession({
      mode: 'deep-research',
      topic,
      categoryId,
      researchDurationMinutes: researchDuration,
    })
  }

  return (
    <div className="flex min-h-screen flex-col">
      <Header
        theme={theme}
        onToggleTheme={handleToggleTheme}
        activeView={activeView}
        onNavigate={setActiveView}
        authUser={authSession?.user ?? null}
        onOpenAuth={() => setAuthModalOpen(true)}
        onSignOut={() => {
          void handleSignOut()
        }}
        geminiReady={geminiReady}
        onOpenGeminiSetup={() => setGeminiModalOpen(true)}
      />

      {activeView === 'progress' ? (
        <ProgressView
          isAuthenticated={isAuthenticated}
          onBack={() => setActiveView('practice')}
          onRequestAuth={() => setAuthModalOpen(true)}
        />
      ) : (
        <>
          <div className="px-6 text-center sm:px-10">
            <h1 className="font-serif text-4xl font-semibold tracking-tight text-ink sm:text-5xl">
              Offscript
            </h1>
            <p className="mt-2 text-sm tracking-wide text-ink-soft">
              Make space for your thoughts.
            </p>
          </div>

          <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center gap-[clamp(1rem,2.6vh,1.75rem)] px-6 py-4 text-center sm:px-10">
            <ModeSelector mode={mode} onChange={setMode} />

            <CategorySelector
              categoryId={categoryId}
              onChange={setCategoryId}
            />

            <TopicArea
              key={`${mode}-${categoryId}`}
              mode={mode}
              categoryId={categoryId}
              duration={activeDuration}
              onStart={handleStart}
            />

            {mode === 'off-the-cuff' ? (
              <DurationSelector
                duration={offTheCuffDuration}
                onChange={setOffTheCuffDuration}
                min={1}
                max={10}
                label="Speak for"
                ariaLabel="Off-the-cuff speaking duration in minutes"
              />
            ) : (
              <DurationSelector
                duration={researchDuration}
                onChange={setResearchDuration}
                min={1}
                max={60}
                label="Research for"
                ariaLabel="Research duration in minutes"
              />
            )}
          </main>
        </>
      )}

      {authModalOpen && (
        <AuthModal
          onClose={() => setAuthModalOpen(false)}
          onAuthenticated={setAuthSession}
        />
      )}
      {geminiModalOpen && (
        <GeminiSetupModal
          isAuthenticated={isAuthenticated}
          onClose={() => setGeminiModalOpen(false)}
          onRequestAuth={() => setAuthModalOpen(true)}
        />
      )}
    </div>
  )
}
