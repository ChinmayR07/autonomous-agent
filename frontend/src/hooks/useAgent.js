import { useState, useRef, useCallback, useEffect } from 'react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const WS_BASE = API_BASE.replace(/^http/, 'ws')

export function useAgent(sessionId) {
  const [isConnected, setIsConnected] = useState(false)
  const [isThinking, setIsThinking] = useState(false)
  const [activeTools, setActiveTools] = useState([])
  const wsRef = useRef(null)
  const listenersRef = useRef({})

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return
    const ws = new WebSocket(`${WS_BASE}/ws/${sessionId}`)
    ws.onopen = () => setIsConnected(true)
    ws.onclose = () => { setIsConnected(false); setTimeout(connect, 3000) }
    ws.onerror = () => ws.close()
    ws.onmessage = (e) => {
      const data = JSON.parse(e.data)
      if (data.type === 'thinking') setIsThinking(true)
      if (data.type === 'tool') setActiveTools(p => [...new Set([...p, data.content])])
      if (data.type === 'done' || data.type === 'error') {
        setIsThinking(false)
        setActiveTools([])
      }
      listenersRef.current[data.type]?.(data)
    }
    wsRef.current = ws
  }, [sessionId])

  useEffect(() => { connect(); return () => wsRef.current?.close() }, [connect])

  const on = useCallback((type, fn) => { listenersRef.current[type] = fn }, [])

  const send = useCallback((message) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ message }))
    }
  }, [])

  return { isConnected, isThinking, activeTools, send, on }
}

export async function uploadFile(file, sessionId) {
  const form = new FormData()
  form.append('file', file)
  form.append('session_id', sessionId)
  form.append('index', 'true')
  const res = await fetch(`${API_BASE}/upload`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function fetchDocuments() {
  const res = await fetch(`${API_BASE}/documents`)
  return res.json()
}

export async function fetchHistory(sessionId) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/history`)
  return res.json()
}

export async function deleteSession(sessionId) {
  return fetch(`${API_BASE}/sessions/${sessionId}`, { method: 'DELETE' })
}

export async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`)
    return res.json()
  } catch {
    return null
  }
}
