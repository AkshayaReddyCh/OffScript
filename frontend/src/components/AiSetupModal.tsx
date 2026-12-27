import { useEffect, useState, type FormEvent } from 'react'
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
import {
  clearAiConfig,
  DEFAULT_PROVIDER_CATALOG,
  getAiConfig,
  isAiReady,
  PROVIDER_KEY_GUIDES,
  saveAiConfig,
  type AiConfigState,
  type AiProviderId,
  type ProviderInfo,
} from '../lib/aiConfig'
import { apiClient } from '../lib/api'

interface AiSetupModalProps {
  isAuthenticated: boolean
  onClose: () => void
  onRequestAuth?: () => void
}

function findProvider(
  catalog: ProviderInfo[],
  id: string,
): ProviderInfo | undefined {
  return catalog.find((p) => p.id === id)
}

export default function AiSetupModal({
  isAuthenticated,
  onClose,
  onRequestAuth,
}: AiSetupModalProps) {
  const [catalog, setCatalog] = useState<ProviderInfo[]>(
    DEFAULT_PROVIDER_CATALOG,
  )
  const initialConfig = getAiConfig()
  const initialReady = isAiReady()

  const [editing, setEditing] = useState(!initialReady)
  const [separateProviders, setSeparateProviders] = useState(
    initialConfig.separateProviders,
  )

  const [sttProvider, setSttProvider] = useState<AiProviderId>(
    initialConfig.stt.provider,
  )
  const [sttModel, setSttModel] = useState(initialConfig.stt.model)
  const [sttKey, setSttKey] = useState(initialConfig.stt.apiKey)
  const [sttBaseUrl, setSttBaseUrl] = useState(initialConfig.stt.baseUrl ?? '')
  const [showSttKey, setShowSttKey] = useState(false)

  const [llmProvider, setLlmProvider] = useState<AiProviderId>(
    initialConfig.llm.provider,
  )
  const [llmModel, setLlmModel] = useState(initialConfig.llm.model)
  const [llmKey, setLlmKey] = useState(initialConfig.llm.apiKey)
  const [llmBaseUrl, setLlmBaseUrl] = useState(initialConfig.llm.baseUrl ?? '')
  const [showLlmKey, setShowLlmKey] = useState(false)

  const [verifying, setVerifying] = useState(false)
  const [statusMessage, setStatusMessage] = useState<string | null>(
    initialReady
      ? 'AI providers are verified for this browser session.'
      : initialConfig.stt.apiKey || initialConfig.llm.apiKey
        ? 'Configuration saved in this browser session (not verified yet).'
        : null,
  )
  const [statusKind, setStatusKind] = useState<
    'verified' | 'error' | 'neutral'
  >(
    initialReady
      ? 'verified'
      : initialConfig.stt.apiKey || initialConfig.llm.apiKey
        ? 'neutral'
        : 'neutral',
  )

  useEffect(() => {
    let cancelled = false
    apiClient
      .listAiProviders()
      .then((res) => {
        if (!cancelled && Array.isArray(res.providers) && res.providers.length) {
          setCatalog(res.providers)
        }
      })
      .catch(() => {
        // Fallback to built-in catalog if offline
      })
    return () => {
      cancelled = true
    }
  }, [])

  const sttSpec = findProvider(catalog, sttProvider)
  const llmSpec = findProvider(catalog, llmProvider)

  const unifiedProviders = catalog.filter(
    (p) => p.supports_stt && p.supports_llm,
  )
  const sttProviders = catalog.filter((p) => p.supports_stt)
  const llmProviders = catalog.filter((p) => p.supports_llm)

  function handleModeToggle(nextSeparate: boolean) {
    setSeparateProviders(nextSeparate)
    setStatusMessage(null)
    if (!nextSeparate) {
      // Ensure unified provider supports both STT and LLM
      const currentSpec = findProvider(catalog, sttProvider)
      const target =
        currentSpec && currentSpec.supports_stt && currentSpec.supports_llm
          ? currentSpec
          : unifiedProviders[0]
      if (target) {
        setSttProvider(target.id)
        setLlmProvider(target.id)
        if (!target.stt_models.includes(sttModel)) {
          setSttModel(target.default_stt_model ?? '')
        }
        if (!target.llm_models.includes(llmModel)) {
          setLlmModel(target.default_llm_model ?? '')
        }
        setLlmKey(sttKey)
        setLlmBaseUrl(sttBaseUrl)
      }
    }
  }

  function handleUnifiedProviderChange(nextId: AiProviderId) {
    const spec = findProvider(catalog, nextId)
    setSttProvider(nextId)
    setLlmProvider(nextId)
    setSttModel(spec?.default_stt_model ?? '')
    setLlmModel(spec?.default_llm_model ?? '')
    setSttBaseUrl('')
    setLlmBaseUrl('')
    setStatusMessage(null)
  }

  function handleSttProviderChange(nextId: AiProviderId) {
    const spec = findProvider(catalog, nextId)
    setSttProvider(nextId)
    setSttModel(spec?.default_stt_model ?? '')
    setSttBaseUrl('')
    setStatusMessage(null)
  }

  function handleLlmProviderChange(nextId: AiProviderId) {
    const spec = findProvider(catalog, nextId)
    setLlmProvider(nextId)
    setLlmModel(spec?.default_llm_model ?? '')
    setLlmBaseUrl('')
    setStatusMessage(null)
  }

  async function handleVerify(e: FormEvent) {
    e.preventDefault()

    const effectiveSttKey = sttKey.trim()
    const effectiveLlmKey = separateProviders ? llmKey.trim() : effectiveSttKey
    const effectiveLlmProvider = separateProviders ? llmProvider : sttProvider
    const effectiveLlmBaseUrl = separateProviders ? llmBaseUrl : sttBaseUrl

    if (!effectiveSttKey) {
      setStatusKind('error')
      setStatusMessage(
        `Please enter your ${sttSpec?.label ?? 'transcription'} API key.`,
      )
      return
    }
    if (!effectiveLlmKey) {
      setStatusKind('error')
      setStatusMessage(
        `Please enter your ${llmSpec?.label ?? 'AI feedback'} API key.`,
      )
      return
    }
    if (!isAuthenticated) {
      setStatusKind('error')
      setStatusMessage('Please sign in first to verify your API key.')
      return
    }

    setVerifying(true)
    setStatusMessage(null)

    try {
      const sttRes = await apiClient.validateAiKey({
        capability: 'stt',
        provider: sttProvider,
        model: sttModel.trim() || undefined,
        base_url: sttBaseUrl.trim() || undefined,
        apiKey: effectiveSttKey,
      })

      if (!sttRes.valid) {
        setStatusKind('error')
        setStatusMessage(`Transcription: ${sttRes.message}`)
        return
      }

      const llmRes = await apiClient.validateAiKey({
        capability: 'llm',
        provider: effectiveLlmProvider,
        model: llmModel.trim() || undefined,
        base_url: effectiveLlmBaseUrl.trim() || undefined,
        apiKey: effectiveLlmKey,
      })

      if (!llmRes.valid) {
        setStatusKind('error')
        setStatusMessage(`AI feedback: ${llmRes.message}`)
        return
      }

      const nextConfig: AiConfigState = {
        separateProviders,
        stt: {
          provider: sttProvider,
          model: sttModel.trim() || (sttSpec?.default_stt_model ?? ''),
          apiKey: effectiveSttKey,
          baseUrl: sttBaseUrl.trim() || undefined,
          verified: true,
        },
        llm: {
          provider: effectiveLlmProvider,
          model: llmModel.trim() || (llmSpec?.default_llm_model ?? ''),
          apiKey: effectiveLlmKey,
          baseUrl: effectiveLlmBaseUrl.trim() || undefined,
          verified: true,
        },
      }
      saveAiConfig(nextConfig)
      setEditing(false)
      setStatusKind('verified')
      setStatusMessage(
        separateProviders
          ? `Verified ${sttSpec?.label ?? sttProvider} (transcription) & ${llmSpec?.label ?? effectiveLlmProvider} (feedback).`
          : llmRes.message,
      )
    } catch (err) {
      setStatusKind('error')
      setStatusMessage(
        err instanceof Error ? err.message : 'Unable to verify API key.',
      )
    } finally {
      setVerifying(false)
    }
  }

  function handleRemove() {
    clearAiConfig()
    const fresh = getAiConfig()
    setSeparateProviders(fresh.separateProviders)
    setSttProvider(fresh.stt.provider)
    setSttModel(fresh.stt.model)
    setSttKey('')
    setSttBaseUrl('')
    setLlmProvider(fresh.llm.provider)
    setLlmModel(fresh.llm.model)
    setLlmKey('')
    setLlmBaseUrl('')
    setEditing(true)
    setStatusKind('neutral')
    setStatusMessage('AI configuration removed from this browser session.')
  }

  const savedConfig = getAiConfig()
  const hasSavedKey = Boolean(
    savedConfig.stt.apiKey.trim() || savedConfig.llm.apiKey.trim(),
  )
  const ready = isAiReady()

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="AI provider setup"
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
          <h2 className="font-serif text-2xl">Connect your AI provider</h2>
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-ink-soft">
          Bring your own API key from Gemini, OpenAI, Groq, Anthropic, or
          Deepgram for speech transcription and transcript feedback.
        </p>

        {/* Connection status banner */}
        <div className="mt-4 flex items-center justify-between gap-2 rounded-xl border border-line bg-cream/70 px-3.5 py-2.5 text-xs">
          <span className="inline-flex items-center gap-2 font-medium text-ink">
            {ready ? (
              <CheckCircle2 size={15} className="text-emerald-600" />
            ) : statusKind === 'error' ? (
              <XCircle size={15} className="text-accent" />
            ) : (
              <KeyRound size={15} className="text-ink-faint" />
            )}
            {ready
              ? savedConfig.separateProviders
                ? `${findProvider(catalog, savedConfig.stt.provider)?.label ?? savedConfig.stt.provider} + ${findProvider(catalog, savedConfig.llm.provider)?.label ?? savedConfig.llm.provider}`
                : `${findProvider(catalog, savedConfig.stt.provider)?.label ?? savedConfig.stt.provider} · Connected`
              : hasSavedKey
                ? 'Key entered (unverified)'
                : 'Not connected'}
          </span>

          {hasSavedKey && !editing && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setEditing(true)}
                className="font-semibold text-ink hover:underline"
              >
                Change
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
          <form onSubmit={handleVerify} className="mt-4 space-y-4">
            {/* Mode toggle */}
            <div className="flex rounded-xl border border-line bg-cream/60 p-1 text-xs">
              <button
                type="button"
                onClick={() => handleModeToggle(false)}
                className={`flex-1 rounded-lg px-3 py-1.5 font-medium transition-colors ${
                  !separateProviders
                    ? 'bg-surface text-ink shadow-xs'
                    : 'text-ink-soft hover:text-ink'
                }`}
              >
                Single provider
              </button>
              <button
                type="button"
                onClick={() => handleModeToggle(true)}
                className={`flex-1 rounded-lg px-3 py-1.5 font-medium transition-colors ${
                  separateProviders
                    ? 'bg-surface text-ink shadow-xs'
                    : 'text-ink-soft hover:text-ink'
                }`}
              >
                Separate STT &amp; feedback
              </button>
            </div>

            {!separateProviders ? (
              <div className="space-y-3 rounded-xl border border-line bg-cream/40 p-4">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="unified-provider-select"
                      className="text-xs font-medium text-ink-soft"
                    >
                      AI provider
                    </label>
                    {sttSpec?.docs_url && (
                      <a
                        href={sttSpec.docs_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent-deep hover:underline"
                      >
                        Get API key
                        <ExternalLink size={11} />
                      </a>
                    )}
                  </div>
                  <select
                    id="unified-provider-select"
                    value={sttProvider}
                    onChange={(e) =>
                      handleUnifiedProviderChange(e.target.value as AiProviderId)
                    }
                    className="w-full rounded-xl border border-line bg-cream px-3 py-2 text-sm text-ink focus:border-ink/40 focus:outline-none"
                  >
                    {unifiedProviders.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>

                {sttSpec?.allows_custom_base_url && (
                  <div className="space-y-1.5">
                    <label
                      htmlFor="unified-base-url"
                      className="block text-xs font-medium text-ink-soft"
                    >
                      Base URL
                    </label>
                    <input
                      id="unified-base-url"
                      type="url"
                      value={sttBaseUrl}
                      onChange={(e) => setSttBaseUrl(e.target.value)}
                      placeholder="https://api.openai.com/v1"
                      className="w-full rounded-xl border border-line bg-cream px-3.5 py-2 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                  </div>
                )}

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="unified-stt-model"
                      className="block text-xs font-medium text-ink-soft"
                    >
                      Transcription model
                    </label>
                    <ModelInput
                      id="unified-stt-model"
                      value={sttModel}
                      suggestions={sttSpec?.stt_models ?? []}
                      onChange={setSttModel}
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="unified-llm-model"
                      className="block text-xs font-medium text-ink-soft"
                    >
                      Feedback model
                    </label>
                    <ModelInput
                      id="unified-llm-model"
                      value={llmModel}
                      suggestions={sttSpec?.llm_models ?? []}
                      onChange={setLlmModel}
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="unified-api-key"
                    className="block text-xs font-medium text-ink-soft"
                  >
                    {sttSpec?.label ?? 'Provider'} API key
                  </label>
                  <ProviderKeySteps providerId={sttProvider} label={sttSpec?.label} />
                  <div className="relative flex items-center">
                    <input
                      id="unified-api-key"
                      type={showSttKey ? 'text' : 'password'}
                      value={sttKey}
                      onChange={(e) => setSttKey(e.target.value)}
                      placeholder={sttSpec?.key_placeholder ?? 'sk-...'}
                      autoComplete="off"
                      spellCheck={false}
                      className="w-full rounded-xl border border-line bg-cream py-2.5 pl-3.5 pr-10 text-sm text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowSttKey((v) => !v)}
                      aria-label={showSttKey ? 'Hide API key' : 'Show API key'}
                      className="absolute right-2.5 rounded-full p-1 text-ink-faint hover:text-ink"
                    >
                      {showSttKey ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                {/* STT section */}
                <div className="space-y-3 rounded-xl border border-line bg-cream/40 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-semibold text-ink">
                      1. Speech-to-Text (Transcription)
                    </p>
                    {sttSpec?.docs_url && (
                      <a
                        href={sttSpec.docs_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent-deep hover:underline"
                      >
                        Get key
                        <ExternalLink size={11} />
                      </a>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <label
                        htmlFor="stt-provider-select"
                        className="block text-[11px] font-medium text-ink-soft"
                      >
                        Provider
                      </label>
                      <select
                        id="stt-provider-select"
                        value={sttProvider}
                        onChange={(e) =>
                          handleSttProviderChange(e.target.value as AiProviderId)
                        }
                        className="w-full rounded-xl border border-line bg-cream px-3 py-2 text-xs text-ink focus:border-ink/40 focus:outline-none"
                      >
                        {sttProviders.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label
                        htmlFor="stt-model-input"
                        className="block text-[11px] font-medium text-ink-soft"
                      >
                        Model
                      </label>
                      <ModelInput
                        id="stt-model-input"
                        value={sttModel}
                        suggestions={sttSpec?.stt_models ?? []}
                        onChange={setSttModel}
                        compact
                      />
                    </div>
                  </div>

                  {sttSpec?.allows_custom_base_url && (
                    <input
                      type="url"
                      value={sttBaseUrl}
                      onChange={(e) => setSttBaseUrl(e.target.value)}
                      placeholder="Custom base URL (https://...)"
                      className="w-full rounded-xl border border-line bg-cream px-3 py-2 text-xs text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                  )}

                  <ProviderKeySteps
                    providerId={sttProvider}
                    label={sttSpec?.label}
                    compact
                  />

                  <div className="relative flex items-center">
                    <input
                      type={showSttKey ? 'text' : 'password'}
                      value={sttKey}
                      onChange={(e) => setSttKey(e.target.value)}
                      placeholder={sttSpec?.key_placeholder ?? 'API key'}
                      autoComplete="off"
                      spellCheck={false}
                      className="w-full rounded-xl border border-line bg-cream py-2 pl-3 pr-9 text-xs text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowSttKey((v) => !v)}
                      aria-label={showSttKey ? 'Hide STT key' : 'Show STT key'}
                      className="absolute right-2 rounded-full p-1 text-ink-faint hover:text-ink"
                    >
                      {showSttKey ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  </div>
                </div>

                {/* LLM section */}
                <div className="space-y-3 rounded-xl border border-line bg-cream/40 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-semibold text-ink">
                      2. Language Model (Transcript Feedback)
                    </p>
                    {llmSpec?.docs_url && (
                      <a
                        href={llmSpec.docs_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent-deep hover:underline"
                      >
                        Get key
                        <ExternalLink size={11} />
                      </a>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <label
                        htmlFor="llm-provider-select"
                        className="block text-[11px] font-medium text-ink-soft"
                      >
                        Provider
                      </label>
                      <select
                        id="llm-provider-select"
                        value={llmProvider}
                        onChange={(e) =>
                          handleLlmProviderChange(e.target.value as AiProviderId)
                        }
                        className="w-full rounded-xl border border-line bg-cream px-3 py-2 text-xs text-ink focus:border-ink/40 focus:outline-none"
                      >
                        {llmProviders.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label
                        htmlFor="llm-model-input"
                        className="block text-[11px] font-medium text-ink-soft"
                      >
                        Model
                      </label>
                      <ModelInput
                        id="llm-model-input"
                        value={llmModel}
                        suggestions={llmSpec?.llm_models ?? []}
                        onChange={setLlmModel}
                        compact
                      />
                    </div>
                  </div>

                  {llmSpec?.allows_custom_base_url && (
                    <input
                      type="url"
                      value={llmBaseUrl}
                      onChange={(e) => setLlmBaseUrl(e.target.value)}
                      placeholder="Custom base URL (https://...)"
                      className="w-full rounded-xl border border-line bg-cream px-3 py-2 text-xs text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                  )}

                  <ProviderKeySteps
                    providerId={llmProvider}
                    label={llmSpec?.label}
                    compact
                  />

                  <div className="relative flex items-center">
                    <input
                      type={showLlmKey ? 'text' : 'password'}
                      value={llmKey}
                      onChange={(e) => setLlmKey(e.target.value)}
                      placeholder={llmSpec?.key_placeholder ?? 'API key'}
                      autoComplete="off"
                      spellCheck={false}
                      className="w-full rounded-xl border border-line bg-cream py-2 pl-3 pr-9 text-xs text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowLlmKey((v) => !v)}
                      aria-label={showLlmKey ? 'Hide LLM key' : 'Show LLM key'}
                      className="absolute right-2 rounded-full p-1 text-ink-faint hover:text-ink"
                    >
                      {showLlmKey ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="submit"
                disabled={verifying || !isAuthenticated}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-accent py-2.5 text-sm font-semibold text-white transition-colors hover:bg-accent-deep disabled:cursor-not-allowed disabled:opacity-60"
              >
                {verifying && <Loader2 size={15} className="animate-spin" />}
                {verifying ? 'Verifying…' : 'Verify & save'}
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
          Security &amp; privacy: Your API keys are kept only in this browser
          tab’s session memory (<code>sessionStorage</code>, cleared when you
          sign out or close the tab) and are never saved to Offscript’s
          database. Audio is processed temporarily and never retained.
        </p>
      </div>
    </div>
  )
}

function ProviderKeySteps({
  providerId,
  label,
  compact = false,
}: {
  providerId: AiProviderId
  label?: string
  compact?: boolean
}) {
  const guide = PROVIDER_KEY_GUIDES[providerId]
  if (!guide?.steps.length) return null

  return (
    <div
      className={`rounded-xl border border-line/80 bg-surface/80 text-ink-soft ${
        compact ? 'px-3 py-2 text-[11px]' : 'px-3.5 py-2.5 text-xs'
      }`}
    >
      <p className="font-semibold text-ink">
        How to get your {label ?? 'provider'} API key:
      </p>
      <ol className="mt-1 list-decimal space-y-0.5 pl-4 leading-relaxed">
        {guide.steps.map((step) => (
          <li key={step.prefix}>
            {step.prefix}
            {step.links?.map((link, idx) => (
              <span key={link.url}>
                {idx > 0 && ' or '}
                <a
                  href={link.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-0.5 font-semibold text-accent-deep underline hover:text-accent"
                >
                  {link.label}
                  <ExternalLink size={10} />
                </a>
              </span>
            ))}
            {step.suffix}
          </li>
        ))}
      </ol>
    </div>
  )
}

function ModelInput({
  id,
  value,
  suggestions,
  onChange,
  compact = false,
}: {
  id: string
  value: string
  suggestions: string[]
  onChange: (next: string) => void
  compact?: boolean
}) {
  const [customMode, setCustomMode] = useState(
    () => Boolean(value) && suggestions.length > 0 && !suggestions.includes(value),
  )

  if (customMode || suggestions.length === 0) {
    return (
      <div className="space-y-1">
        <input
          id={id}
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Model ID"
          className={`w-full rounded-xl border border-line bg-cream px-3 text-ink placeholder:text-ink-faint focus:border-ink/40 focus:outline-none ${
            compact ? 'py-2 text-xs' : 'py-2 text-sm'
          }`}
        />
        {suggestions.length > 0 && (
          <button
            type="button"
            onClick={() => {
              setCustomMode(false)
              onChange(suggestions[0])
            }}
            className="text-[11px] font-medium text-ink-soft hover:text-ink hover:underline"
          >
            Choose from preset models
          </button>
        )}
      </div>
    )
  }

  return (
    <select
      id={id}
      value={suggestions.includes(value) ? value : '__custom__'}
      onChange={(e) => {
        if (e.target.value === '__custom__') {
          setCustomMode(true)
          onChange('')
        } else {
          onChange(e.target.value)
        }
      }}
      className={`w-full rounded-xl border border-line bg-cream px-3 text-ink focus:border-ink/40 focus:outline-none ${
        compact ? 'py-2 text-xs' : 'py-2 text-sm'
      }`}
    >
      {suggestions.map((m) => (
        <option key={m} value={m}>
          {m}
        </option>
      ))}
      <option value="__custom__">Custom model…</option>
    </select>
  )
}
