import { useEffect, useRef } from 'react'
import { websocketUrl } from './api'

export const BROWSER_AUDIO_ID = 'browser'
const SAMPLE_RATE = 48_000
const CHANNELS = 2
const PREBUFFER = 0.06
const MAX_BUFFER = 0.18

export function useBrowserAudio() {
  const active = useRef<(() => void) | null>(null)

  useEffect(() => () => active.current?.(), [])

  const close = () => active.current?.()

  const open = async (onError: () => void) => {
    close()
    const context = new AudioContext({ latencyHint: 'interactive' })
    const socket = new WebSocket(websocketUrl('/api/v1/browser-audio'))
    socket.binaryType = 'arraybuffer'
    let next = 0
    let ready = false
    let intentional = false

    const token = new Promise<string>((resolve, reject) => {
      const timeout = window.setTimeout(() => reject(new Error('浏览器音频连接超时')), 5000)
      socket.onclose = () => {
        window.clearTimeout(timeout)
        if (!ready) reject(new Error('浏览器音频连接已关闭'))
        if (ready && !intentional) {
          close()
          onError()
        }
      }
      socket.onmessage = ({ data }) => {
        if (typeof data === 'string') {
          window.clearTimeout(timeout)
          ready = true
          resolve(JSON.parse(data).token as string)
          return
        }
        if (!(data instanceof ArrayBuffer) || data.byteLength % 8 !== 0 || !data.byteLength) return
        const now = context.currentTime
        if (next > now + MAX_BUFFER) return
        if (next < now) next = now + PREBUFFER
        const pcm = new Float32Array(data)
        const buffer = context.createBuffer(CHANNELS, pcm.length / CHANNELS, SAMPLE_RATE)
        for (let channel = 0; channel < CHANNELS; channel++) {
          const output = buffer.getChannelData(channel)
          for (let i = 0; i < output.length; i++) output[i] = pcm[i * CHANNELS + channel]
        }
        const source = context.createBufferSource()
        source.buffer = buffer
        source.connect(context.destination)
        source.onended = () => source.disconnect()
        source.start(next)
        next += buffer.duration
      }
    })

    active.current = () => {
      intentional = true
      active.current = null
      socket.close()
      void context.close()
    }
    try {
      const [id] = await Promise.all([token, context.resume()])
      return id
    } catch (error) {
      close()
      throw error
    }
  }

  return { open, close }
}
