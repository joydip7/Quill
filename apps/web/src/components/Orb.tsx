"use client"
import { useEffect, useRef, useState } from "react"
import { createOrb } from "@/lib/orbShader"
import type { VoicePhase } from "@/lib/voiceSession"

type OrbProps = { phase: VoicePhase; stream?: MediaStream | null; className?: string }

/** How loud the microphone is, from 0 to 1. It never opens a microphone itself. */
function useLoudness(stream: MediaStream | null | undefined) {
  const read = useRef<(() => number) | null>(null)

  useEffect(() => {
    if (!stream) return
    const audio = new AudioContext()
    const analyser = audio.createAnalyser()
    analyser.fftSize = 256
    audio.createMediaStreamSource(stream).connect(analyser)
    const levels = new Uint8Array(analyser.frequencyBinCount)
    read.current = () => {
      analyser.getByteFrequencyData(levels)
      return Math.min(levels.reduce((sum, level) => sum + level, 0) / levels.length / 70, 1)
    }
    return () => {
      read.current = null
      void audio.close()
    }
  }, [stream])

  return read
}

/** What the orb does when there is no sound to follow: breathe, think or speak. */
function pretend(phase: VoicePhase, time: number): number {
  if (phase === "speaking") {
    return 0.35 + 0.3 * Math.abs(Math.sin(time * 6.1) * Math.sin(time * 2.3) + Math.sin(time * 9.7) / 3)
  }
  if (phase === "listening") return 0.24 + 0.1 * Math.sin(time * 3)
  if (phase === "thinking" || phase === "starting") return 0.12
  return 0.05 + 0.05 * Math.sin(time * 1.2)
}

const FLOW: Partial<Record<VoicePhase, number>> = { thinking: 2.6, starting: 1.6, speaking: 1 }

const Orb = ({ phase, stream, className = "" }: OrbProps) => {
  const canvas = useRef<HTMLCanvasElement | null>(null)
  const loudness = useLoudness(stream)
  const current = useRef(phase)
  const [plain, setPlain] = useState(false)

  useEffect(() => {
    current.current = phase
  }, [phase])

  useEffect(() => {
    const element = canvas.current
    if (!element) return
    const draw = createOrb(element)
    if (!draw) {
      // Known only after asking the browser for WebGL.
      setPlain(true)
      return
    }
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let frame = 0
    let clock = 20
    let last = performance.now()
    let level = 0
    let flow = 0
    let visible = true

    const animate = (now: number) => {
      frame = requestAnimationFrame(animate)
      const passed = Math.min((now - last) / 1000, 0.1)
      last = now
      if (!visible) return
      const target = loudness.current?.() ?? pretend(current.current, now / 1000)
      level += (target - level) * Math.min(passed * 11, 1)
      flow += ((FLOW[current.current] ?? 0) - flow) * Math.min(passed * 3, 1)
      clock += passed * (1 + flow * 0.9) // runs faster, but never jumps
      draw(clock, level, flow)
    }
    const fit = new ResizeObserver(() => {
      const pixels = Math.min(element.clientWidth * Math.min(devicePixelRatio, 2), 900)
      element.width = element.height = Math.max(Math.round(pixels), 80)
      draw(clock, level, flow)
    })
    fit.observe(element)
    if (!still) frame = requestAnimationFrame(animate)
    const watcher = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting))
    watcher.observe(element)
    return () => {
      cancelAnimationFrame(frame)
      watcher.disconnect()
      fit.disconnect()
    }
  }, [loudness])

  return (
    <div aria-hidden className={`grid place-items-center ${className}`}>
      {plain ? (
        <div className="size-[58%] rounded-full bg-linear-to-br from-[#fff0cc] via-[#ff996b] to-[#c21f30]" />
      ) : (
        <canvas ref={canvas} className="size-full" />
      )}
    </div>
  )
}

export default Orb
