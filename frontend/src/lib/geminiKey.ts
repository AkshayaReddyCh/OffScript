import {
  AI_CONFIG_CHANGED_EVENT,
  clearAiConfig,
  getAiConfig,
  isAiReady,
  saveAiConfig,
} from './aiConfig'

export const GEMINI_KEY_CHANGED_EVENT = AI_CONFIG_CHANGED_EVENT

export function getGeminiApiKey(): string | null {
  const cfg = getAiConfig()
  const key = cfg.stt.apiKey.trim() || cfg.llm.apiKey.trim()
  return key || null
}

export function isGeminiKeyVerified(): boolean {
  return isAiReady()
}

export function setGeminiApiKey(key: string, verified: boolean): void {
  const cleaned = key.trim()
  if (!cleaned) {
    clearAiConfig()
    return
  }
  const cfg = getAiConfig()
  saveAiConfig({
    ...cfg,
    stt: { ...cfg.stt, apiKey: cleaned, verified },
    llm: { ...cfg.llm, apiKey: cleaned, verified },
  })
}

export function clearGeminiApiKey(): void {
  clearAiConfig()
}
