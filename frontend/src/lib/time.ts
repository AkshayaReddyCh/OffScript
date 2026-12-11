export function formatTime(totalSeconds: number): string {
  const safeSeconds = Math.max(0, totalSeconds)
  const m = Math.floor(safeSeconds / 60)
  const s = safeSeconds % 60
  return `${m}:${s.toString().padStart(2, '0')}`
}
