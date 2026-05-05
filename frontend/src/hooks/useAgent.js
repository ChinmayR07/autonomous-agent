import { useState, useRef, useCallback, useEffect } from 'react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const WS_BASE  = API_BASE.replace(/^http/, 'ws')
const API_KEY  = import.meta.env.VITE_API_KEY || ''

/** Attach X-API-Key header to every fetch call */
function authHeaders(extra = {}) {
  return API_KEY ? { 'X-API-Key': API_KEY, ...extra } : { ...extra }
}

/**
 * useAgent — manages WebSocket connection + streaming state.
 *
 * Exposes:
 *   isConnected   — WebSocket live
 *   isThinking    — agent currently running
 *   activeTools   — tools currently in use
 *   streamTokens  — accumulated token string (live rendering)
 *   send(msg)     — send a user message
 *   on(type, fn)  — register an event handler
 */
export function useAgent(sessionId) {
  const [isConnected, setIsConnected]   = useState(false)
  const [isThinking, setIsThinking]     = useState(false)
  const [activeTools, setActiveTools]   = useState([])
  const [streamTokens, setStreamTokens] = useState('')
  const wsRef       = useRef(null)
  const listenersRef = useRef({})
  const reconnectRef = useRef(null)

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const wsUrl = API_KEY ? `${WS_BASE}/ws/${sessionId}?token=${encodeURIComponent(API_KEY)}` : `${WS_BASE}/ws/${sessionId}`
    const ws = new WebSocket(wsUrl)

    ws.onopen = () => {
      setIsConnected(true)
      if (reconnectRef.current) { clearTimeout(reconnectRef.current); reconnectRef.current = null }
    }

    ws.onclose = () => {
      setIsConnected(false)
      setIsThinking(false)
      reconnectRef.current = setTimeout(connect, 3000)
    }

    ws.onerror = () => ws.close()

    ws.onmessage = (e) => {
      const data = JSON.parse(e.data)

      switch (data.type) {
        case 'token':
          // Append streaming token to live buffer
          setStreamTokens(prev => prev + data.content)
          break
        case 'tool_start':
          setActiveTools(prev => [...new Set([...prev, data.tool])])
          break
        case 'tool_end':
          // Keep showing briefly, cleared on done
          break
        case 'done':
          setIsThinking(false)
          setActiveTools([])
          setStreamTokens('')         // clear stream buffer — full message arrives
          break
        case 'error':
          setIsThinking(false)
          setActiveTools([])
          setStreamTokens('')
          break
        default:
          break
      }

      // Fire registered listener
      listenersRef.current[data.type]?.(data)
      listenersRef.current['*']?.(data)   // wildcard for trace panel
    }

    wsRef.current = ws
  }, [sessionId])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectRef.current) clearTimeout(reconnectRef.current)
      wsRef.current?.close()
    }
  }, [connect])

  const on = useCallback((type, fn) => {
    listenersRef.current[type] = fn
  }, [])

  const send = useCallback((message) => {
    if (wsRef.current?.readyState !== WebSocket.OPEN) return
    setIsThinking(true)
    setStreamTokens('')
    wsRef.current.send(JSON.stringify({ message }))
  }, [])

  return { isConnected, isThinking, activeTools, streamTokens, send, on }
}

// ── REST helpers ──────────────────────────────────────────────────────────────

export async function uploadFile(file, sessionId) {
  const form = new FormData()
  form.append('file', file)
  form.append('session_id', sessionId)
  form.append('index', 'true')
  const res = await fetch(`${API_BASE}/upload`, { method: 'POST', headers: authHeaders(), body: form })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function fetchDocuments(sessionId) {
  const url = new URL(`${API_BASE}/documents`)
  if (sessionId) url.searchParams.set('session_id', sessionId)
  const res = await fetch(url.toString(), { headers: authHeaders() })
  return res.json()
}

export async function fetchHistory(sessionId) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/history`, { headers: authHeaders() })
  return res.json()
}

export async function fetchTrace(sessionId) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/trace`, { headers: authHeaders() })
  return res.json()
}

export async function deleteSession(sessionId) {
  return fetch(`${API_BASE}/sessions/${sessionId}`, { method: 'DELETE', headers: authHeaders() })
}

export async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`)
    return res.json()
  } catch { return null }
}
