import {
  CATEGORIES,
  QUESTIONS,
  RESEARCH_QUESTIONS,
  type ModeId,
} from '../data/questions'

const lastTopicByMode: Record<ModeId, string | null> = {
  'off-the-cuff': null,
  'deep-research': null,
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

export function drawTopic(
  pool: string[],
  current: string | null,
  mode: ModeId = 'off-the-cuff',
): string {
  const excluded = new Set(
    [current, lastTopicByMode[mode]].filter((q): q is string => q !== null),
  )
  const candidates = pool.filter((q) => !excluded.has(q))
  const source = candidates.length > 0 ? candidates : pool
  const next = source[Math.floor(Math.random() * source.length)]
  lastTopicByMode[mode] = next
  return next
}
