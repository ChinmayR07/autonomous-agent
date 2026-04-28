import React, { useState, useEffect, useRef, useCallback } from 'react'
import { v4 as uuidv4 } from 'uuid'
import { Bot, Menu, X } from 'lucide-react'
import { useAgent, deleteSession } from './hooks/useAgent'
import { ChatMessage, ThinkingMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import { Sidebar } from './components/Sidebar'

const WELCOME = {
  id: 'welcome',
  role: 'assistant',
  content: `# 👋 Welcome to AutoAgent

I'm an autonomous AI agent with access to powerful tools:

- **🌐 Web Browser** — I can browse websites and search Google
- **📄 File Reader** — Upload PDFs, CSVs, DOCX and I'll read them
- **🔍 RAG Search** — Semantic search over your indexed documents  
- **🐍 Python** — I can run code for calculations and data processing

**Try asking me:**
- *"Find the latest pricing for AWS S3 and summarize it"*
- *"Search for top ML papers this week"*
- *"Read my uploaded PDF and extract key points"*

Upload files in the sidebar, then ask questions about them!`,
  timestamp: new Date().toISOString(),
  tools_used: [],
}

function getStoredSession() {
  return localStorage.getItem('agent_session_id') || uuidv4()
}

export default function App() {
  const [sessionId, setSessionId] = useState(getStoredSession)
  const [messages, setMessages] = useState([WELCOME])
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [indexedDocs, setIndexedDocs] = useState(0)
  const bottomRef = useRef()

  const { isConnected, isThinking, activeTools, send, on } = useAgent(sessionId)

  // Persist session
  useEffect(() => {
    localStorage.setItem('agent_session_id', sessionId)
  }, [sessionId])

  // Handle WS messages
  useEffect(() => {
    on('done', (data) => {
      setMessages(prev => [...prev, {
        id: uuidv4(),
        role: 'assistant',
        content: data.content,
        tools_used: data.tools_used || [],
        iterations: data.iterations,
        timestamp: new Date().toISOString(),
      }])
    })
    on('error', (data) => {
      setMessages(prev => [...prev, {
        id: uuidv4(),
        role: 'assistant',
        type: 'error',
        content: data.content,
        timestamp: new Date().toISOString(),
      }])
    })
  }, [on])

  // Auto-scroll
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isThinking])

  const handleSend = useCallback((text) => {
    setMessages(prev => [...prev, {
      id: uuidv4(),
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    }])
    send(text)
  }, [send])

  const handleNewSession = useCallback(() => {
    const id = uuidv4()
    setSessionId(id)
    setMessages([WELCOME])
  }, [])

  const handleDeleteSession = useCallback(async (id) => {
    await deleteSession(id)
    handleNewSession()
  }, [handleNewSession])

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: 'var(--bg-primary)' }}>
      {/* Sidebar */}
      <div
        className="flex-shrink-0 transition-all duration-300 overflow-hidden"
        style={{ width: sidebarOpen ? '280px' : '0px' }}
      >
        <div style={{ width: '280px', height: '100%' }}>
          <Sidebar
            sessionId={sessionId}
            onNewSession={handleNewSession}
            onDeleteSession={handleDeleteSession}
            isConnected={isConnected}
            indexedDocs={indexedDocs}
            onFileIndexed={() => setIndexedDocs(n => n + 1)}
          />
        </div>
      </div>

      {/* Main chat area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top bar */}
        <header className="flex items-center gap-3 px-4 py-3 flex-shrink-0"
          style={{ borderBottom: '1px solid var(--border)', background: 'var(--bg-secondary)' }}>
          <button onClick={() => setSidebarOpen(p => !p)}
            className="p-1.5 rounded-lg transition-all hover:opacity-70"
            style={{ color: 'var(--text-dim)', background: 'var(--bg-hover)' }}>
            {sidebarOpen ? <X size={16} /> : <Menu size={16} />}
          </button>
          <div className="flex items-center gap-2">
            <Bot size={16} style={{ color: 'var(--accent)' }} />
            <span className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
              Autonomous Agent
            </span>
          </div>
          {isThinking && (
            <div className="flex items-center gap-2 ml-auto">
              <div className="flex gap-1">
                {activeTools.map(t => (
                  <span key={t} className="text-xs px-2 py-0.5 rounded-full font-mono"
                    style={{ background: 'rgba(99,102,241,0.15)', color: 'var(--accent-bright)', border: '1px solid rgba(99,102,241,0.3)' }}>
                    {t.replace('_', ' ')}
                  </span>
                ))}
              </div>
              <span className="text-xs" style={{ color: 'var(--text-dim)' }}>working…</span>
            </div>
          )}
        </header>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto py-2">
          {messages.map(msg => <ChatMessage key={msg.id} message={msg} />)}
          {isThinking && <ThinkingMessage activeTools={activeTools} />}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <ChatInput
          onSend={handleSend}
          disabled={isThinking || !isConnected}
          placeholder={
            !isConnected ? "Connecting to agent…" :
            isThinking ? "Agent is working…" :
            "Ask the agent anything…"
          }
        />
      </div>
    </div>
  )
}
