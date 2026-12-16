import { ChevronDown, ChevronUp, LocateFixed, Maximize2, ZoomIn, ZoomOut } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { MidiPianoRoll } from '../types'

const VOICE_COLORS = [
  '#18a7a0', '#ef9f32', '#d65d67', '#5b8def', '#9b72cf', '#3d9b65',
  '#d17c45', '#398fa8', '#b65f9f', '#7e9c3a', '#ba735c', '#6678b8', '#2d887b',
]

interface Props {
  data: MidiPianoRoll | null
  assignments?: Record<string, number> | null
  audioRef?: React.RefObject<HTMLAudioElement | null>
  progress?: number | null
  playing?: boolean
  errorMessage?: string
  compact?: boolean
  activeVoiceId?: string | null
  onVoiceSelect?: (voiceId: string) => void
  transport?: ReactNode
}

interface Size {
  width: number
  height: number
  ratio: number
}

function canvasContext(canvas: HTMLCanvasElement, size: Size) {
  const width = Math.max(1, Math.round(size.width * size.ratio))
  const height = Math.max(1, Math.round(size.height * size.ratio))
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
  const context = canvas.getContext('2d')
  context?.setTransform(size.ratio, 0, 0, size.ratio, 0, 0)
  return context
}

export default function MidiFilePianoRoll({
  data,
  assignments,
  audioRef,
  progress = null,
  playing = false,
  errorMessage,
  compact = false,
  activeVoiceId = null,
  onVoiceSelect,
  transport,
}: Props) {
  const rootRef = useRef<HTMLDivElement>(null)
  const gridRef = useRef<HTMLCanvasElement>(null)
  const notesRef = useRef<HTMLCanvasElement>(null)
  const playheadRef = useRef<HTMLCanvasElement>(null)
  const [cursor, setCursor] = useState(progress)
  const dragRef = useRef<{ x: number; start: number } | null>(null)
  const initialZoom = useRef(true)
  const [size, setSize] = useState<Size>({ width: 1, height: compact ? 196 : 230, ratio: 1 })
  const [zoom, setZoom] = useState(1)
  const [manualStart, setViewStart] = useState(0)
  const [followPlayback, setFollowPlayback] = useState(true)
  const [collapsed, setCollapsed] = useState(() => window.matchMedia?.('(max-width: 600px)').matches ?? false)

  const duration = Math.max(0.001, data?.duration_seconds ?? 1)
  const visibleDuration = duration / zoom
  const maxViewStart = Math.max(0, duration - visibleDuration)
  const viewStart = followPlayback && cursor != null
    ? Math.max(0, Math.min(maxViewStart, cursor * duration - visibleDuration * 0.3))
    : manualStart
  const pitchMin = Math.max(0, (data?.pitch_min ?? 60) - 2)
  const pitchMax = Math.min(127, (data?.pitch_max ?? 72) + 2)
  const pitchSpan = Math.max(1, pitchMax - pitchMin + 1)
  const keyboardWidth = compact ? 46 : 54
  const rollWidth = Math.max(1, size.width - keyboardWidth)

  useEffect(() => {
    const root = rootRef.current
    if (!root) return undefined
    const update = () => {
      const bounds = root.getBoundingClientRect()
      setSize({
        width: Math.max(1, bounds.width),
        height: Math.max(1, bounds.height),
        ratio: Math.min(2, window.devicePixelRatio || 1),
      })
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(root)
    return () => observer.disconnect()
  }, [collapsed])

  useEffect(() => {
    setViewStart((current) => Math.min(current, maxViewStart))
  }, [maxViewStart])

  const geometry = useMemo(() => ({
    x: (seconds: number) => keyboardWidth + ((seconds - viewStart) / visibleDuration) * rollWidth,
    y: (pitch: number) => ((pitchMax - pitch + 0.25) / pitchSpan) * size.height,
    noteHeight: Math.max(2, size.height / pitchSpan * 0.64),
  }), [keyboardWidth, pitchMax, pitchSpan, rollWidth, size.height, viewStart, visibleDuration])

  const indexedNotes = useMemo(() => {
    const notes = data?.voices.flatMap((voice, voiceIndex) => {
      const instrumentId = assignments?.[voice.id] ?? voice.suggested_instrument_id ?? voiceIndex
      return voice.notes.map((note) => ({
        note,
        voiceId: voice.id,
        color: VOICE_COLORS[Math.abs(instrumentId) % VOICE_COLORS.length],
      }))
    }) ?? []
    notes.sort((left, right) => left.note.start_seconds - right.note.start_seconds)
    return {
      notes,
      maxDuration: notes.reduce((maximum, item) => Math.max(maximum, item.note.duration_seconds), 0),
    }
  }, [assignments, data])

  useLayoutEffect(() => {
    const canvas = gridRef.current
    if (!canvas || collapsed) return
    const context = canvasContext(canvas, size)
    if (!context) return
    context.clearRect(0, 0, size.width, size.height)
    context.fillStyle = '#10181c'
    context.fillRect(0, 0, size.width, size.height)
    for (let pitch = pitchMin; pitch <= pitchMax; pitch += 1) {
      const y = geometry.y(pitch)
      const rowHeight = size.height / pitchSpan
      const pitchClass = pitch % 12
      const blackKey = [1, 3, 6, 8, 10].includes(pitchClass)
      context.fillStyle = blackKey ? '#151f23' : '#1a2529'
      context.fillRect(keyboardWidth, y - rowHeight * 0.5, rollWidth, rowHeight)
      context.strokeStyle = pitch % 12 === 0 ? '#405159' : '#26343a'
      context.lineWidth = pitch % 12 === 0 ? 1.2 : 0.5
      context.beginPath()
      context.moveTo(keyboardWidth, y)
      context.lineTo(size.width, y)
      context.stroke()

      context.fillStyle = blackKey ? '#26343a' : '#e7ecee'
      context.fillRect(0, y - rowHeight * 0.48, blackKey ? keyboardWidth * 0.68 : keyboardWidth, rowHeight * 0.92)
      if (pitchClass === 0 && rowHeight >= 5) {
        context.fillStyle = '#53636a'
        context.font = `${Math.max(9, Math.min(12, rowHeight * 0.72))}px system-ui, sans-serif`
        context.fillText(`C${Math.floor(pitch / 12) - 1}`, 5, y + Math.min(4, rowHeight * 0.3))
      }
    }
    context.strokeStyle = '#566970'
    context.lineWidth = 1
    context.beginPath()
    context.moveTo(keyboardWidth, 0)
    context.lineTo(keyboardWidth, size.height)
    context.stroke()
    const bpm = data?.timing.tempo_changes[0]?.bpm ?? 120
    const beatsPerMeasure = data?.timing.time_signatures[0]?.numerator ?? 4
    const beatSeconds = 60 / Math.max(1, bpm)
    const firstBeat = Math.floor(viewStart / beatSeconds)
    const lastBeat = Math.ceil((viewStart + visibleDuration) / beatSeconds)
    const measureWidth = beatsPerMeasure * beatSeconds / visibleDuration * rollWidth
    const labelEvery = Math.max(1, Math.ceil(52 / Math.max(1, measureWidth)))
    context.font = '12px system-ui, sans-serif'
    for (let beat = firstBeat; beat <= lastBeat; beat += 1) {
      const x = geometry.x(beat * beatSeconds)
      const measure = beat % beatsPerMeasure === 0
      context.strokeStyle = measure ? '#607078' : '#314047'
      context.lineWidth = measure ? 1.2 : 0.6
      context.beginPath()
      context.moveTo(x, 0)
      context.lineTo(x, size.height)
      context.stroke()
      const measureNumber = Math.floor(beat / beatsPerMeasure) + 1
      if (measure && (measureNumber - 1) % labelEvery === 0) {
        context.fillStyle = '#9aabb2'
        context.fillText(String(measureNumber), x + 5, 15)
      }
    }
  }, [collapsed, data, geometry, keyboardWidth, pitchMax, pitchMin, pitchSpan, rollWidth, size, viewStart, visibleDuration])

  useLayoutEffect(() => {
    const canvas = notesRef.current
    if (!canvas || collapsed) return
    const context = canvasContext(canvas, size)
    if (!context) return
    context.clearRect(0, 0, size.width, size.height)
    data?.voices.forEach((voice, voiceIndex) => {
      const instrumentId = assignments?.[voice.id] ?? voice.suggested_instrument_id ?? voiceIndex
      const color = VOICE_COLORS[Math.abs(instrumentId) % VOICE_COLORS.length]
      context.fillStyle = color
      context.globalAlpha = activeVoiceId && activeVoiceId !== voice.id ? 0.35 : 0.9
      for (const note of voice.notes) {
        const noteEnd = note.start_seconds + note.duration_seconds
        if (noteEnd < viewStart || note.start_seconds > viewStart + visibleDuration) continue
        const x = Math.max(keyboardWidth, geometry.x(note.start_seconds))
        const endX = Math.min(size.width, geometry.x(noteEnd))
        const width = Math.max(2, endX - x)
        context.fillRect(x, geometry.y(note.pitch) - geometry.noteHeight / 2, width, geometry.noteHeight)
      }
    })
    context.globalAlpha = 1
  }, [activeVoiceId, assignments, collapsed, data, geometry, keyboardWidth, size, viewStart, visibleDuration])

  const paintPlayhead = useCallback((value: number | null) => {
    const canvas = playheadRef.current
    if (!canvas || collapsed) return
    const context = canvasContext(canvas, size)
    if (!context) return
    context.clearRect(0, 0, size.width, size.height)
    if (value == null) return
    const playTime = Math.max(0, Math.min(1, value)) * duration
    const x = geometry.x(playTime)
    if (x < keyboardWidth || x > size.width) return

    let low = 0
    let high = indexedNotes.notes.length
    const earliest = playTime - indexedNotes.maxDuration
    while (low < high) {
      const middle = (low + high) >>> 1
      if (indexedNotes.notes[middle].note.start_seconds < earliest) low = middle + 1
      else high = middle
    }
    for (let index = low; index < indexedNotes.notes.length; index += 1) {
      const item = indexedNotes.notes[index]
      if (item.note.start_seconds > playTime) break
      if (item.note.start_seconds + item.note.duration_seconds < playTime) continue
      const noteX = Math.max(keyboardWidth, geometry.x(item.note.start_seconds))
      const noteEndX = Math.min(size.width, geometry.x(item.note.start_seconds + item.note.duration_seconds))
      context.globalAlpha = activeVoiceId && activeVoiceId !== item.voiceId ? 0.45 : 1
      context.fillStyle = '#f6d06e'
      context.fillRect(noteX, geometry.y(item.note.pitch) - geometry.noteHeight, Math.max(3, noteEndX - noteX), geometry.noteHeight * 1.7)
      context.fillStyle = item.color
      context.fillRect(0, geometry.y(item.note.pitch) - geometry.noteHeight, keyboardWidth, geometry.noteHeight * 1.7)
    }
    context.globalAlpha = 1
    context.strokeStyle = '#f3b94d'
    context.lineWidth = 2
    context.beginPath()
    context.moveTo(x, 0)
    context.lineTo(x, size.height)
    context.stroke()
  }, [activeVoiceId, collapsed, duration, geometry, indexedNotes, keyboardWidth, size])

  // Keep all three layers on the same viewport for each paint.
  useLayoutEffect(() => {
    paintPlayhead(cursor)
  }, [cursor, paintPlayhead])

  useLayoutEffect(() => {
    if (!playing || progress == null || collapsed) {
      setCursor(progress)
      return
    }
    if (initialZoom.current) {
      initialZoom.current = false
      setZoom(4)
    }
    const start = performance.now()
    let lastPaint = -Infinity
    let frame: number
    const animate = (now: number) => {
      if (now - lastPaint >= 1000 / 30) {
        lastPaint = now
        const audio = audioRef?.current
        if (audio && Number.isFinite(audio.duration) && audio.duration > 0) {
          // The media clock also follows seeks, buffering and loops.
          setCursor(audio.currentTime / audio.duration)
        } else {
          // Board playback only supplies periodic progress samples.
          const projected = Math.min(1, progress + (now - start) / 1000 / duration)
          setCursor(previous => Math.max(previous ?? 0, projected))
        }
      }
      frame = requestAnimationFrame(animate)
    }
    animate(start)
    return () => cancelAnimationFrame(frame)
  }, [audioRef, collapsed, duration, playing, progress])

  function changeZoom(next: number) {
    initialZoom.current = false
    const clamped = Math.max(1, Math.min(16, next))
    const center = viewStart + visibleDuration / 2
    const nextVisible = duration / clamped
    setZoom(clamped)
    setViewStart(Math.max(0, Math.min(duration - nextVisible, center - nextVisible / 2)))
  }

  function pointerDown(event: React.PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture(event.pointerId)
    dragRef.current = { x: event.clientX, start: viewStart }
  }

  function pointerMove(event: React.PointerEvent<HTMLDivElement>) {
    if (!dragRef.current || zoom <= 1) return
    if (Math.abs(dragRef.current.x - event.clientX) <= 4 && followPlayback) return
    setFollowPlayback(false)
    const delta = (dragRef.current.x - event.clientX) / Math.max(1, size.width) * visibleDuration
    setViewStart(Math.max(0, Math.min(maxViewStart, dragRef.current.start + delta)))
  }

  function pointerUp(event: React.PointerEvent<HTMLDivElement>) {
    const dragged = dragRef.current && Math.abs(dragRef.current.x - event.clientX) > 4
    dragRef.current = null
    if (dragged || !data || !onVoiceSelect) return
    const bounds = event.currentTarget.getBoundingClientRect()
    if (event.clientX - bounds.left < keyboardWidth) return
    const seconds = viewStart + ((event.clientX - bounds.left - keyboardWidth) / Math.max(1, bounds.width - keyboardWidth)) * visibleDuration
    const pitch = Math.round(pitchMax - ((event.clientY - bounds.top) / bounds.height) * pitchSpan)
    const voice = data.voices.find((candidate) => candidate.notes.some((note) => (
      note.pitch === pitch
      && seconds >= note.start_seconds
      && seconds <= note.start_seconds + note.duration_seconds
    )))
    if (voice) onVoiceSelect(voice.id)
  }

  return (
    <section className={`midi-file-roll ${compact ? 'is-compact' : ''} ${collapsed ? 'is-collapsed' : ''}`} aria-label="MIDI 文件钢琴卷帘">
      <div className="midi-file-roll-toolbar">
        <div className="midi-file-roll-title">
          <strong>PIANO ROLL</strong>
          <span>{playing ? '播放中 · ' : ''}{data ? `${data.note_count} 音符 · ${data.voices.length} 声部` : errorMessage ? '卷帘不可用' : '正在载入音符'}</span>
        </div>
        {transport}
        <div className="midi-file-roll-actions">
          <button type="button" className="icon-button" title="缩小时间轴" onClick={() => changeZoom(zoom / 2)} disabled={zoom <= 1}><ZoomOut size={18} /></button>
          <output>{zoom.toFixed(0)}×</output>
          <button type="button" className="icon-button" title="放大时间轴" onClick={() => changeZoom(zoom * 2)} disabled={zoom >= 16}><ZoomIn size={18} /></button>
          <button type="button" className={`icon-button ${followPlayback ? 'is-active' : ''}`} title={followPlayback ? '关闭自动跟随' : '开启自动跟随'} onClick={() => { setViewStart(viewStart); setFollowPlayback(!followPlayback) }}><LocateFixed size={18} /></button>
          <button type="button" className="icon-button" title="显示完整曲目" onClick={() => { initialZoom.current = false; setZoom(1); setViewStart(0); setFollowPlayback(false) }}><Maximize2 size={18} /></button>
          <button type="button" className="icon-button roll-collapse" title={collapsed ? '展开卷帘' : '折叠卷帘'} onClick={() => setCollapsed((value) => !value)}>
            {collapsed ? <ChevronDown size={20} /> : <ChevronUp size={20} />}
          </button>
        </div>
      </div>
      {!collapsed && (
        <div
          ref={rootRef}
          className="midi-file-roll-canvas"
          role="img"
          aria-label="MIDI 文件音符时间轴"
          onPointerDown={pointerDown}
          onPointerMove={pointerMove}
          onPointerUp={pointerUp}
          onPointerCancel={() => { dragRef.current = null }}
        >
          <canvas ref={gridRef} />
          <canvas ref={notesRef} />
          <canvas ref={playheadRef} />
          {!data && <span className={`midi-file-roll-loading ${errorMessage ? 'is-error' : ''}`}>{errorMessage ?? '正在分析 MIDI'}</span>}
        </div>
      )}
    </section>
  )
}
