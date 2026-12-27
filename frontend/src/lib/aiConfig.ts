export type AiProviderId =
  | 'gemini'
  | 'openai'
  | 'groq'
  | 'anthropic'
  | 'deepgram'
  | 'openai_compatible'

export interface ProviderInfo {
  id: AiProviderId
  label: string
  supports_stt: boolean
  supports_llm: boolean
  default_stt_model: string | null
  default_llm_model: string | null
  stt_models: string[]
  llm_models: string[]
  allows_custom_base_url: boolean
  key_placeholder: string
  docs_url: string
}

export interface ProviderCapabilityConfig {
  provider: AiProviderId
  model: string
  apiKey: string
  baseUrl?: string
  verified: boolean
}

export interface AiConfigState {
  separateProviders: boolean
  stt: ProviderCapabilityConfig
  llm: ProviderCapabilityConfig
}

export const DEFAULT_PROVIDER_CATALOG: ProviderInfo[] = [
  {
    id: 'gemini',
    label: 'Google Gemini',
    supports_stt: true,
    supports_llm: true,
    default_stt_model: 'gemini-3.5-transcribe',
    default_llm_model: 'gemini-3.5-flash-lite',
    stt_models: ['gemini-3.5-transcribe', 'gemini-2.5-flash', 'gemini-2.5-pro'],
    llm_models: ['gemini-3.5-flash-lite', 'gemini-2.5-flash', 'gemini-2.5-pro'],
    allows_custom_base_url: false,
    key_placeholder: 'AIza...',
    docs_url: 'https://aistudio.google.com/apikey',
  },
  {
    id: 'openai',
    label: 'OpenAI',
    supports_stt: true,
    supports_llm: true,
    default_stt_model: 'whisper-1',
    default_llm_model: 'gpt-4o-mini',
    stt_models: ['whisper-1', 'gpt-4o-mini-transcribe', 'gpt-4o-transcribe'],
    llm_models: ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1'],
    allows_custom_base_url: false,
    key_placeholder: 'sk-...',
    docs_url: 'https://platform.openai.com/api-keys',
  },
  {
    id: 'groq',
    label: 'Groq',
    supports_stt: true,
    supports_llm: true,
    default_stt_model: 'whisper-large-v3-turbo',
    default_llm_model: 'llama-3.3-70b-versatile',
    stt_models: ['whisper-large-v3-turbo', 'whisper-large-v3'],
    llm_models: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant'],
    allows_custom_base_url: false,
    key_placeholder: 'gsk_...',
    docs_url: 'https://console.groq.com/keys',
  },
  {
    id: 'anthropic',
    label: 'Anthropic',
    supports_stt: false,
    supports_llm: true,
    default_stt_model: null,
    default_llm_model: 'claude-3-5-haiku-latest',
    stt_models: [],
    llm_models: [
      'claude-3-5-haiku-latest',
      'claude-sonnet-4-20250514',
      'claude-3-7-sonnet-latest',
    ],
    allows_custom_base_url: false,
    key_placeholder: 'sk-ant-...',
    docs_url: 'https://console.anthropic.com/settings/keys',
  },
  {
    id: 'deepgram',
    label: 'Deepgram',
    supports_stt: true,
    supports_llm: false,
    default_stt_model: 'nova-3',
    default_llm_model: null,
    stt_models: ['nova-3', 'nova-2'],
    llm_models: [],
    allows_custom_base_url: false,
    key_placeholder: 'dg_...',
    docs_url: 'https://console.deepgram.com/',
  },
  {
    id: 'openai_compatible',
    label: 'OpenAI-Compatible (Custom)',
    supports_stt: true,
    supports_llm: true,
    default_stt_model: 'whisper-1',
    default_llm_model: 'gpt-4o-mini',
    stt_models: ['whisper-1'],
    llm_models: ['gpt-4o-mini'],
    allows_custom_base_url: true,
    key_placeholder: 'sk-...',
    docs_url: '',
  },
]

export interface ProviderKeyStepLink {
  label: string
  url: string
}

export interface ProviderKeyStep {
  prefix: string
  links?: ProviderKeyStepLink[]
  suffix?: string
}

export interface ProviderKeyGuide {
  steps: ProviderKeyStep[]
}

export const PROVIDER_KEY_GUIDES: Record<AiProviderId, ProviderKeyGuide> = {
  gemini: {
    steps: [
      {
        prefix: 'Open ',
        links: [
          { label: 'Google AI Studio', url: 'https://aistudio.google.com/apikey' },
        ],
        suffix: ' and sign in with your Google account.',
      },
      {
        prefix:
          'Click "Create API key", select or create a Google Cloud project, and copy the key (starts with AIza...).',
      },
      {
        prefix:
          'Paste the key into the field below and click "Verify & save".',
      },
    ],
  },
  openai: {
    steps: [
      {
        prefix: 'Open ',
        links: [
          {
            label: 'OpenAI API Keys',
            url: 'https://platform.openai.com/api-keys',
          },
        ],
        suffix: ' and sign in.',
      },
      {
        prefix:
          'Click "Create new secret key", give it a name (e.g. Offscript), and copy the key right away (starts with sk-...).',
      },
      {
        prefix:
          'Paste the key into the field below and click "Verify & save".',
      },
    ],
  },
  groq: {
    steps: [
      {
        prefix: 'Open ',
        links: [{ label: 'Groq Console Keys', url: 'https://console.groq.com/keys' }],
        suffix: ' and sign in.',
      },
      {
        prefix:
          'Click "Create API Key", enter a name, and copy the generated key (starts with gsk_...).',
      },
      {
        prefix:
          'Paste the key into the field below and click "Verify & save".',
      },
    ],
  },
  anthropic: {
    steps: [
      {
        prefix: 'Open ',
        links: [
          {
            label: 'Anthropic Console Keys',
            url: 'https://console.anthropic.com/settings/keys',
          },
        ],
        suffix: ' and sign in.',
      },
      {
        prefix:
          'Click "Create Key", name it, and copy the secret key immediately (starts with sk-ant-...).',
      },
      {
        prefix:
          'Paste the key into the field below and click "Verify & save".',
      },
    ],
  },
  deepgram: {
    steps: [
      {
        prefix: 'Open ',
        links: [
          { label: 'Deepgram Console', url: 'https://console.deepgram.com/' },
        ],
        suffix: ' and sign in to your project.',
      },
      {
        prefix:
          'Go to "API Keys" in the sidebar, click "Create a New API Key", and copy the key.',
      },
      {
        prefix:
          'Paste the key into the field below and click "Verify & save".',
      },
    ],
  },
  openai_compatible: {
    steps: [
      {
        prefix: 'Open your provider’s dashboard (e.g. ',
        links: [
          { label: 'xAI Grok Console', url: 'https://console.x.ai' },
          { label: 'OpenRouter Keys', url: 'https://openrouter.ai/keys' },
        ],
        suffix: ') and create/copy an API key.',
      },
      {
        prefix:
          'Enter the provider’s Base URL (e.g. https://api.x.ai/v1 for Grok) and choose or type the model ID.',
      },
      {
        prefix:
          'Paste the API key into the field below and click "Verify & save".',
      },
    ],
  },
}

const AI_CONFIG_SESSION_STORAGE = 'offscript:ai_config'
const LEGACY_GEMINI_KEY_STORAGE = 'offscript:gemini_api_key'
const LEGACY_GEMINI_VERIFIED_STORAGE = 'offscript:gemini_key_verified'
export const AI_CONFIG_CHANGED_EVENT = 'offscript:ai-config-changed'

let inMemoryConfig: AiConfigState | null = null

export function createDefaultAiConfig(): AiConfigState {
  return {
    separateProviders: false,
    stt: {
      provider: 'gemini',
      model: 'gemini-3.5-transcribe',
      apiKey: '',
      verified: false,
    },
    llm: {
      provider: 'gemini',
      model: 'gemini-3.5-flash-lite',
      apiKey: '',
      verified: false,
    },
  }
}

function readSessionStorage(key: string): string | null {
  if (typeof window === 'undefined') return null
  try {
    return window.sessionStorage.getItem(key)
  } catch {
    return null
  }
}

function writeSessionStorage(key: string, value: string | null): void {
  if (typeof window === 'undefined') return
  try {
    if (value === null) {
      window.sessionStorage.removeItem(key)
    } else {
      window.sessionStorage.setItem(key, value)
    }
  } catch {
    // Ignore storage errors
  }
}

function notifyChanged(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AI_CONFIG_CHANGED_EVENT))
  }
}

export function getAiConfig(): AiConfigState {
  if (inMemoryConfig) return inMemoryConfig

  const raw = readSessionStorage(AI_CONFIG_SESSION_STORAGE)
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as AiConfigState
      if (parsed?.stt?.provider && parsed?.llm?.provider) {
        inMemoryConfig = parsed
        return inMemoryConfig
      }
    } catch {
      // Fall through to legacy/default
    }
  }

  const legacyKey = readSessionStorage(LEGACY_GEMINI_KEY_STORAGE)?.trim()
  if (legacyKey) {
    const legacyVerified =
      readSessionStorage(LEGACY_GEMINI_VERIFIED_STORAGE) === 'true'
    const migrated = createDefaultAiConfig()
    migrated.stt.apiKey = legacyKey
    migrated.stt.verified = legacyVerified
    migrated.llm.apiKey = legacyKey
    migrated.llm.verified = legacyVerified
    inMemoryConfig = migrated
    return inMemoryConfig
  }

  return createDefaultAiConfig()
}

export function saveAiConfig(config: AiConfigState): void {
  inMemoryConfig = config
  writeSessionStorage(AI_CONFIG_SESSION_STORAGE, JSON.stringify(config))
  writeSessionStorage(LEGACY_GEMINI_KEY_STORAGE, null)
  writeSessionStorage(LEGACY_GEMINI_VERIFIED_STORAGE, null)
  notifyChanged()
}

export function clearAiConfig(): void {
  inMemoryConfig = null
  writeSessionStorage(AI_CONFIG_SESSION_STORAGE, null)
  writeSessionStorage(LEGACY_GEMINI_KEY_STORAGE, null)
  writeSessionStorage(LEGACY_GEMINI_VERIFIED_STORAGE, null)
  notifyChanged()
}

export function hasAiSttKey(): boolean {
  return Boolean(getAiConfig().stt.apiKey.trim())
}

export function hasAiLlmKey(): boolean {
  return Boolean(getAiConfig().llm.apiKey.trim())
}

export function isAiReady(): boolean {
  const cfg = getAiConfig()
  return (
    Boolean(cfg.stt.apiKey.trim()) &&
    cfg.stt.verified &&
    Boolean(cfg.llm.apiKey.trim()) &&
    cfg.llm.verified
  )
}

export function getAiRequestHeaders(): Record<string, string> {
  const cfg = getAiConfig()
  const headers: Record<string, string> = {}

  if (cfg.stt.apiKey.trim()) {
    headers['X-STT-Provider'] = cfg.stt.provider
    if (cfg.stt.model.trim()) headers['X-STT-Model'] = cfg.stt.model.trim()
    headers['X-STT-Api-Key'] = cfg.stt.apiKey.trim()
    if (cfg.stt.baseUrl?.trim()) {
      headers['X-STT-Base-Url'] = cfg.stt.baseUrl.trim()
    }
  }

  if (cfg.llm.apiKey.trim()) {
    headers['X-LLM-Provider'] = cfg.llm.provider
    if (cfg.llm.model.trim()) headers['X-LLM-Model'] = cfg.llm.model.trim()
    headers['X-LLM-Api-Key'] = cfg.llm.apiKey.trim()
    if (cfg.llm.baseUrl?.trim()) {
      headers['X-LLM-Base-Url'] = cfg.llm.baseUrl.trim()
    }
  }

  return headers
}
