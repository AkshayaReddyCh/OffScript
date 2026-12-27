import { useEffect, useState } from 'react'
import AboutView from './components/AboutView'
import AiSetupModal from './components/AiSetupModal'
import AuthModal from './components/AuthModal'
import DeepResearchSession from './components/DeepResearchSession'
import Header from './components/Header'
import ProgressView from './components/ProgressView'
import ResetPasswordView from './components/ResetPasswordView'
import SpeakingSession from './components/SpeakingSession'
import TopicArea from './components/TopicArea'
import {
  CategorySelector,
  DurationSelector,
  ModeSelector,
} from './components/Selectors'
import type { ModeId } from './data/questions'
import {
  AI_CONFIG_CHANGED_EVENT,
  isAiReady,
} from './lib/aiConfig'
import {
  AUTH_EXPIRED_EVENT,
  consumeAuthRedirectFromUrl,
  loadAuthSession,
  signOut,
  type AuthSession,
} from './lib/auth'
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
  const [activeView, setActiveView] = useState<'practice' | 'progress' | 'about'>(
    'about',
  )
  const [authSession, setAuthSession] = useState<AuthSession | null>(
    loadAuthSession,
  )
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [authModalMode, setAuthModalMode] = useState<'signin' | 'signup' | 'forgot'>('signin')
  const [authModalError, setAuthModalError] = useState<string | null>(null)
  const [recoveryState, setRecoveryState] = useState<{
    active: boolean
    accessToken?: string
    error?: string
  }>({ active: false })
  const [aiModalOpen, setAiModalOpen] = useState(false)
  const [aiReady, setAiReady] = useState<boolean>(() => isAiReady())

  // Independent duration settings preserved across mode switches
  const [offTheCuffDuration, setOffTheCuffDuration] = useState(1)
  const [researchDuration, setResearchDuration] = useState(10)
  const [researchSpeakingDuration, setResearchSpeakingDuration] = useState(1)

  const [session, setSession] = useState<ActiveSession | null>(null)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  useEffect(() => {
    let cancelled = false
    void consumeAuthRedirectFromUrl().then((result) => {
      if (cancelled) return
      if (result.kind === 'signed_in') {
        setAuthSession(result.session)
        setAuthModalOpen(false)
        setAuthModalError(null)
      } else if (result.kind === 'oauth_error') {
        setAuthModalMode('signin')
        setAuthModalError(result.error)
        setAuthModalOpen(true)
      } else if (result.kind === 'recovery') {
        setRecoveryState({
          active: true,
          accessToken: result.accessToken,
          error: result.error,
        })
      }
    })

    const onExpired = () => {
      setAuthSession(null)
    }
    const onAiChanged = () => {
      setAiReady(isAiReady())
    }
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired)
    window.addEventListener(AI_CONFIG_CHANGED_EVENT, onAiChanged)
    return () => {
      cancelled = true
      window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired)
      window.removeEventListener(AI_CONFIG_CHANGED_EVENT, onAiChanged)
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

  if (recoveryState.active) {
    return (
      <ResetPasswordView
        accessToken={recoveryState.accessToken}
        initialError={recoveryState.error}
        onDone={(openSignIn, openForgot) => {
          setRecoveryState({ active: false })
          window.history.replaceState(null, '', '/')
          if (openSignIn) {
            setAuthModalMode(openForgot ? 'forgot' : 'signin')
            setAuthModalError(null)
            setAuthModalOpen(true)
          }
        }}
      />
    )
  }

  if (session?.mode === 'off-the-cuff') {
    return (
      <>
        <SpeakingSession
          topic={session.topic}
          durationMinutes={session.durationMinutes}
          onExit={() => setSession(null)}
          isAuthenticated={isAuthenticated}
          onRequestAuth={() => {
            setAuthModalMode('signin')
            setAuthModalError(null)
            setAuthModalOpen(true)
          }}
          onOpenGeminiSetup={() => setAiModalOpen(true)}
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
            initialMode={authModalMode}
            initialError={authModalError}
            onClose={() => {
              setAuthModalOpen(false)
              setAuthModalError(null)
            }}
            onAuthenticated={setAuthSession}
          />
        )}
        {aiModalOpen && (
          <AiSetupModal
            isAuthenticated={isAuthenticated}
            onClose={() => setAiModalOpen(false)}
            onRequestAuth={() => {
              setAuthModalMode('signin')
              setAuthModalError(null)
              setAuthModalOpen(true)
            }}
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
          onRequestAuth={() => {
            setAuthModalMode('signin')
            setAuthModalError(null)
            setAuthModalOpen(true)
          }}
          onOpenGeminiSetup={() => setAiModalOpen(true)}
        />
        {authModalOpen && (
          <AuthModal
            initialMode={authModalMode}
            initialError={authModalError}
            onClose={() => {
              setAuthModalOpen(false)
              setAuthModalError(null)
            }}
            onAuthenticated={setAuthSession}
          />
        )}
        {aiModalOpen && (
          <AiSetupModal
            isAuthenticated={isAuthenticated}
            onClose={() => setAiModalOpen(false)}
            onRequestAuth={() => {
              setAuthModalMode('signin')
              setAuthModalError(null)
              setAuthModalOpen(true)
            }}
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
        onOpenAuth={() => {
          setAuthModalMode('signin')
          setAuthModalError(null)
          setAuthModalOpen(true)
        }}
        onSignOut={() => {
          void handleSignOut()
        }}
        geminiReady={aiReady}
        onOpenGeminiSetup={() => setAiModalOpen(true)}
      />

      {activeView === 'progress' ? (
        <ProgressView
          isAuthenticated={isAuthenticated}
          onBack={() => setActiveView('practice')}
          onRequestAuth={() => {
            setAuthModalMode('signin')
            setAuthModalError(null)
            setAuthModalOpen(true)
          }}
        />
      ) : activeView === 'about' ? (
        <AboutView onGoHome={() => setActiveView('practice')} />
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
          initialMode={authModalMode}
          initialError={authModalError}
          onClose={() => {
            setAuthModalOpen(false)
            setAuthModalError(null)
          }}
          onAuthenticated={setAuthSession}
        />
      )}
      {aiModalOpen && (
        <AiSetupModal
          isAuthenticated={isAuthenticated}
          onClose={() => setAiModalOpen(false)}
          onRequestAuth={() => {
            setAuthModalMode('signin')
            setAuthModalError(null)
            setAuthModalOpen(true)
          }}
        />
      )}
    </div>
  )
}
