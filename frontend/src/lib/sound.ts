let ctx: AudioContext | null = null
let enabled = true

export function setSoundEnabled(value: boolean) {
  enabled = value
}

export function isSoundEnabled() {
  return enabled
}

function getContext(): AudioContext | null {
  if (typeof window === 'undefined') return null
  try {
    if (!ctx) {
      const Ctor =
        window.AudioContext ??
        (window as unknown as { webkitAudioContext?: typeof AudioContext })
          .webkitAudioContext
      if (!Ctor) return null
      ctx = new Ctor()
    }
    if (ctx.state === 'suspended') void ctx.resume()
    return ctx
  } catch {
    return null
  }
}

function tone(
  freq: number,
  startOffset: number,
  duration: number,
  peak: number,
  type: OscillatorType = 'sine',
) {
  const c = getContext()
  if (!c) return
  try {
    const t = c.currentTime + startOffset
    const osc = c.createOscillator()
    const gain = c.createGain()
    osc.type = type
    osc.frequency.setValueAtTime(freq, t)
    gain.gain.setValueAtTime(0.0001, t)
    gain.gain.exponentialRampToValueAtTime(peak, t + 0.008)
    gain.gain.exponentialRampToValueAtTime(0.0001, t + duration)
    osc.connect(gain)
    gain.connect(c.destination)
    osc.start(t)
    osc.stop(t + duration + 0.02)
  } catch {
    // Audio is best-effort; never break the UI
  }
}

export function playTick() {
  if (!enabled) return
  tone(1500, 0, 0.045, 0.035, 'triangle')
}

export function playLand() {
  if (!enabled) return
  tone(523.25, 0, 0.35, 0.06)
  tone(659.25, 0.07, 0.4, 0.05)
  tone(783.99, 0.14, 0.5, 0.045)
}
