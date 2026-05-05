import React, { useState, useEffect, useRef, useCallback } from 'react'
import { v4 as uuidv4 } from 'uuid'
import { Bot, Menu, X, GitBranch, MessageSquare } from 'lucide-react'
import { useAgent, deleteSession, fetchHistory, fetchTrace } from './hooks/useAgent'
import { ChatMessage, StreamingMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import { Sidebar } from './components/Sidebar'
import { TracePanel } from './components/TracePanel'

const WELCOME = {
  id: 'welcome',
  role: 'assistant',
  content: `# 👋 Welcome to AutoAgent

I'm an autonomous AI agent with streaming execution and full trace visibility.

**Tools available:**
- 🌐 **Web Browser** — browse real websites via Playwright
- 📄 **File Reader** — read PDFs, CSVs, DOCX you upload
- 🔍 **RAG Search** — semantic search over your indexed docs
- 🐍 **Python** — run code for data processing
- 🐙 **GitHub** — search repos, read files, list issues

**Try asking:**
- *"Search GitHub for trending Python AI projects this month"*
- *"Find AWS S3 pricing and compare to GCS"*
- *"Read my uploaded PDF and extract key points"*

Watch the **Trace panel →** to see my reasoning step-by-step as I work.`,
  timestamp: new Date().toISOString(),
  tools_used: [],
}

function getStoredSession() {
  return localStorage.getItem('agent_session_id') || uuidv4()
}

function getStoredSessions(currentSessionId) {
  try {
    const stored = JSON.parse(localStorage.getItem('agent_sessions_v2') || '[]')
    const sessions = Array.isArray(stored) ? stored.filter(Boolean) : []
    const merged = [currentSessionId, ...sessions].filter(Boolean)
    return [...new Set(merged)]
  } catch {
    return [currentSessionId]
  }
}

function getStoredChatNames() {
  try {
    return JSON.parse(localStorage.getItem('agent_chat_names') || '{}')
  } catch {
    return {}
  }
}

function titleFromPrompt(prompt) {
  const cleaned = prompt
    .replace(/\s+/g, ' ')
    .replace(/[^\w\s.,?!:/-]/g, '')
    .trim()

  if (!cleaned) return 'New chat'

  const words = cleaned.split(' ').slice(0, 7).join(' ')
  return words.length > 48 ? `${words.slice(0, 45)}...` : words
}

function historyToMessages(history) {
  if (!Array.isArray(history) || history.length === 0) return [WELCOME]
  return history.map(item => ({
    id: uuidv4(),
    role: item.role,
    content: item.content,
    timestamp: new Date().toISOString(),
    tools_used: [],
  }))
}

export default function App() {
  const [sessionId, setSessionId]       = useState(getStoredSession)
  const [sessions, setSessions]         = useState(() => getStoredSessions(sessionId))
  const [messages, setMessages]         = useState([WELCOME])
  const [chatNames, setChatNames]       = useState(getStoredChatNames)
  const [sidebarOpen, setSidebarOpen]   = useState(true)
  const [traceOpen, setTraceOpen]       = useState(true)
  const [completedTrace, setCompletedTrace] = useState([])   // finished steps
  const [liveTrace, setLiveTrace]       = useState([])        // in-progress steps
  const [indexedDocs, setIndexedDocs]   = useState(0)
  const bottomRef = useRef()

  const { isConnected, isThinking, activeTools, streamTokens, send, on } =
    useAgent(sessionId)

  useEffect(() => {
    localStorage.setItem('agent_session_id', sessionId)
  }, [sessionId])

  useEffect(() => {
    localStorage.setItem('agent_sessions_v2', JSON.stringify(sessions))
  }, [sessions])

  useEffect(() => {
    localStorage.setItem('agent_chat_names', JSON.stringify(chatNames))
  }, [chatNames])

  useEffect(() => {
    let cancelled = false

    setMessages([WELCOME])
    setCompletedTrace([])
    setLiveTrace([])

    async function restoreSession() {
      try {
        const [historyData, traceData] = await Promise.all([
          fetchHistory(sessionId),
          fetchTrace(sessionId),
        ])
        if (cancelled) return
        setMessages(historyToMessages(historyData.history))
        setCompletedTrace(traceData.trace || [])
      } catch {
        if (!cancelled) {
          setMessages([WELCOME])
          setCompletedTrace([])
        }
      }
    }

    restoreSession()
    return () => { cancelled = true }
  }, [sessionId])

  // Handle all WebSocket events
  useEffect(() => {
    // Live trace events during execution
    on('tool_start', (data) => {
      setLiveTrace(prev => [...prev, {
        type: 'tool_call',
        step: prev.length + 1,
        tool: data.tool,
        args: data.args,
        timestamp: data.timestamp,
      }])
    })

    on('tool_end', (data) => {
      setLiveTrace(prev => prev.map(s =>
        s.tool === data.tool && !s.status
          ? { ...s, output_preview: data.output_preview, status: data.status }
          : s
      ))
    })

    on('trace_step', (data) => {
      // Planner steps from the graph
      setLiveTrace(prev => {
        const already = prev.find(s => s.type === 'planner' && s.step === data.step.step)
        if (already) return prev
        return [...prev, data.step]
      })
    })

    on('done', (data) => {
      // Finalise: move live trace to completed, add message
      setCompletedTrace(prev => [...prev, ...(data.trace?.length ? data.trace : liveTrace)])
      setLiveTrace([])

      setMessages(prev => [...prev, {
        id: uuidv4(),
        role: 'assistant',
        content: data.response || '(no response)',
        tools_used: data.tools_used || [],
        iterations: data.iterations,
        timestamp: new Date().toISOString(),
      }])
    })

    on('error', (data) => {
      setLiveTrace([])
      setMessages(prev => [...prev, {
        id: uuidv4(),
        role: 'assistant',
        type: 'error',
        content: data.content,
        timestamp: new Date().toISOString(),
      }])
    })
  }, [on])

  // Scroll to bottom on new messages or tokens
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamTokens])

  const handleSend = useCallback((text) => {
    setLiveTrace([])   // clear live trace for new query
    setChatNames(prev => {
      if (prev[sessionId] && prev[sessionId] !== 'New chat') return prev
      return { ...prev, [sessionId]: titleFromPrompt(text) }
    })
    setSessions(prev => [sessionId, ...prev.filter(id => id !== sessionId)])
    setMessages(prev => [...prev, {
      id: uuidv4(),
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    }])
    send(text)
  }, [send, sessionId])

  const handleNewSession = useCallback(() => {
    const id = uuidv4()
    setSessionId(id)
    setSessions(prev => [id, ...prev.filter(existing => existing !== id)])
    setChatNames(prev => ({ ...prev, [id]: 'New chat' }))
    setMessages([WELCOME])
    setCompletedTrace([])
    setLiveTrace([])
  }, [])

  const handleDeleteSession = useCallback(async (id) => {
    await deleteSession(id)
    const remaining = sessions.filter(existing => existing !== id)
    setChatNames(prev => {
      const next = { ...prev }
      delete next[id]
      return next
    })
    setSessions(remaining)

    if (id === sessionId) {
      if (remaining.length > 0) {
        setSessionId(remaining[0])
      } else {
        const nextId = uuidv4()
        setSessions([nextId])
        setChatNames(prev => ({ ...prev, [nextId]: 'New chat' }))
        setSessionId(nextId)
      }
    }
  }, [sessionId, sessions])

  const handleSelectSession = useCallback((id) => {
    if (id === sessionId) return
    setSessionId(id)
  }, [sessionId])

  const handleRenameChat = useCallback((name) => {
    const safeName = name.trim() || 'New chat'
    setChatNames(prev => ({ ...prev, [sessionId]: safeName }))
  }, [sessionId])

  // All trace = completed + live
  const allTrace = [...completedTrace, ...liveTrace]
  const chatName = chatNames[sessionId] || 'New chat'

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: 'var(--bg-primary)' }}>

      {/* ── Left Sidebar ── */}
      <div className="flex-shrink-0 transition-all duration-300 overflow-hidden"
        style={{ width: sidebarOpen ? '260px' : '0px' }}>
        <div style={{ width: '260px', height: '100%' }}>
          <Sidebar
            sessionId={sessionId}
            sessions={sessions}
            chatNames={chatNames}
            chatName={chatName}
            onRenameChat={handleRenameChat}
            onSelectSession={handleSelectSession}
            onNewSession={handleNewSession}
            onDeleteSession={handleDeleteSession}
            isConnected={isConnected}
            indexedDocs={indexedDocs}
            onFileIndexed={() => setIndexedDocs(n => n + 1)}
          />
        </div>
      </div>

      {/* ── Main Chat ── */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">

        {/* Top bar */}
        <header className="flex items-center gap-3 px-4 py-3 flex-shrink-0"
          style={{ borderBottom: '1px solid var(--border)', background: 'var(--bg-secondary)' }}>
          <button onClick={() => setSidebarOpen(p => !p)}
            className="p-1.5 rounded-lg transition-all hover:opacity-70"
            style={{ color: 'var(--text-dim)', background: 'var(--bg-hover)' }}>
            {sidebarOpen ? <X size={15} /> : <Menu size={15} />}
          </button>

          <div className="flex items-center gap-2">
            <MessageSquare size={15} style={{ color: 'var(--accent)' }} />
            <span className="text-sm font-semibold truncate max-w-[240px]" style={{ color: 'var(--text-primary)' }}>
              {chatName}
            </span>
            <span className="text-xs px-1.5 py-0.5 rounded font-mono"
              style={{ background: 'rgba(99,102,241,0.15)', color: 'var(--accent-bright)' }}>
              v2
            </span>
          </div>

          {/* Live tool indicator */}
          {isThinking && activeTools.length > 0 && (
            <div className="flex items-center gap-1.5 ml-2">
              {activeTools.map(t => (
                <span key={t} className="text-xs px-2 py-0.5 rounded-full font-mono animate-pulse"
                  style={{ background: 'rgba(99,102,241,0.15)', color: 'var(--accent-bright)', border: '1px solid rgba(99,102,241,0.3)' }}>
                  {t.replace('_', ' ')}
                </span>
              ))}
            </div>
          )}

          {/* Tab toggles */}
          <div className="ml-auto flex gap-1">
            <button onClick={() => setTraceOpen(p => !p)}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all"
              style={{
                background: traceOpen ? 'rgba(99,102,241,0.15)' : 'var(--bg-hover)',
                color: traceOpen ? 'var(--accent-bright)' : 'var(--text-dim)',
                border: traceOpen ? '1px solid rgba(99,102,241,0.3)' : '1px solid var(--border)',
              }}>
              <GitBranch size={12} /> Trace
            </button>
          </div>
        </header>

        {/* Chat + Trace split */}
        <div className="flex flex-1 overflow-hidden">

          {/* Messages */}
          <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
            <div className="flex-1 overflow-y-auto py-2">
              {messages.map(msg => <ChatMessage key={msg.id} message={msg} />)}

              {/* Live streaming message */}
              {isThinking && (
                <StreamingMessage tokens={streamTokens} activeTools={activeTools} />
              )}

              <div ref={bottomRef} />
            </div>

            <ChatInput
              onSend={handleSend}
              disabled={isThinking || !isConnected}
              placeholder={
                !isConnected ? 'Connecting to agent…'
                : isThinking  ? 'Agent is working…'
                : 'Ask the agent anything…'
              }
            />
          </div>

          {/* ── Trace Panel ── */}
          {traceOpen && (
            <div className="flex-shrink-0 overflow-hidden transition-all duration-300"
              style={{ width: '320px', borderLeft: '1px solid var(--border)', background: 'var(--bg-secondary)' }}>
              <TracePanel
                trace={completedTrace}
                isThinking={isThinking}
                liveEvents={liveTrace}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
