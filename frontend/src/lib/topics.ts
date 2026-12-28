import {
  CATEGORIES,
  QUESTIONS,
  RESEARCH_QUESTIONS,
  type ModeId,
} from '../data/questions'

const LAST_TOPIC_KEY_PREFIX = 'offscript:last_topic:'
const RECENT_TOPICS_KEY_PREFIX = 'offscript:recent_topics:'
const MAX_RECENT_HISTORY = 5

const lastTopicByMode: Record<ModeId, string | null> = {
  'off-the-cuff': null,
  'deep-research': null,
}

function readStoredString(key: string): string | null {
  if (typeof window === 'undefined') return null
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function readRecentTopics(key: string): string[] {
  const raw = readStoredString(key)
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === 'string')
      : []
  } catch {
    return []
  }
}

function recordTopicChoice(
  mode: ModeId,
  categoryId: string,
  topic: string,
): void {
  lastTopicByMode[mode] = topic
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(`${LAST_TOPIC_KEY_PREFIX}${mode}`, topic)
    const recentKey = `${RECENT_TOPICS_KEY_PREFIX}${mode}:${categoryId}`
    const prev = readRecentTopics(recentKey).filter((t) => t !== topic)
    const next = [topic, ...prev].slice(0, MAX_RECENT_HISTORY)
    window.localStorage.setItem(recentKey, JSON.stringify(next))
  } catch {
    // Ignore storage errors
  }
}

export function getPool(
  categoryId: string,
  mode: ModeId = 'off-the-cuff',
): string[] {
  const bank = mode === 'deep-research' ? RESEARCH_QUESTIONS : QUESTIONS
  if (categoryId === 'general') {
    return CATEGORIES.flatMap((c) => bank[c.id] ?? [])
  }
  return bank[categoryId] ?? bank.general
}

export function drawInitialTopic(
  pool: string[],
  mode: ModeId = 'off-the-cuff',
  categoryId = 'general',
): string {
  if (pool.length === 0) return ''
  if (pool.length === 1) {
    recordTopicChoice(mode, categoryId, pool[0])
    return pool[0]
  }

  const storedLast = readStoredString(`${LAST_TOPIC_KEY_PREFIX}${mode}`)
  const lastModeTopic = lastTopicByMode[mode] ?? storedLast
  const recent = readRecentTopics(
    `${RECENT_TOPICS_KEY_PREFIX}${mode}:${categoryId}`,
  )
  const immediatePrev = recent[0] ?? lastModeTopic

  const excludedRecent = new Set(recent)
  if (lastModeTopic) excludedRecent.add(lastModeTopic)

  let candidates = pool.filter((q) => !excludedRecent.has(q))
  if (candidates.length === 0 && immediatePrev) {
    candidates = pool.filter((q) => q !== immediatePrev)
  }
  if (candidates.length === 0) {
    candidates = pool
  }

  const chosen = candidates[Math.floor(Math.random() * candidates.length)]
  recordTopicChoice(mode, categoryId, chosen)
  return chosen
}

export function drawTopic(
  pool: string[],
  current: string | null,
  mode: ModeId = 'off-the-cuff',
  categoryId = 'general',
): string {
  const storedLast = readStoredString(`${LAST_TOPIC_KEY_PREFIX}${mode}`)
  const excluded = new Set(
    [current, lastTopicByMode[mode], storedLast].filter(
      (q): q is string => typeof q === 'string' && q.length > 0,
    ),
  )
  const candidates = pool.filter((q) => !excluded.has(q))
  const source =
    candidates.length > 0
      ? candidates
      : current
        ? pool.filter((q) => q !== current)
        : pool
  const finalSource = source.length > 0 ? source : pool
  const next = finalSource[Math.floor(Math.random() * finalSource.length)]
  recordTopicChoice(mode, categoryId, next)
  return next
}
