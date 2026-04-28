import React, { useState, useEffect } from 'react'
import { Bot, Plus, Trash2, FileText, ChevronRight, Zap, Circle } from 'lucide-react'
import { FileUploadPanel } from './FileUpload'
import { fetchDocuments } from '../hooks/useAgent'

const EXAMPLE_PROMPTS = [
  "Search for the latest OpenAI GPT pricing and summarize differences from Claude.",
  "What are the top 5 trending GitHub repos today?",
  "Read the uploaded PDF and give me a 3-bullet summary.",
  "Find AWS S3 storage pricing and create a comparison table.",
  "Search LinkedIn for senior ML engineer jobs in NYC.",
]

export function Sidebar({ sessionId, onNewSession, onDeleteSession, isConnected, indexedDocs, onFileIndexed }) {
  const [docs, setDocs] = useState([])
  const [showPrompts, setShowPrompts] = useState(true)

  useEffect(() => {
    fetchDocuments().then(d => setDocs(d.documents || [])).catch(() => {})
  }, [indexedDocs])

  return (
    <aside className="flex flex-col h-full overflow-hidden" style={{ background: 'var(--bg-secondary)', borderRight: '1px solid var(--border)' }}>
      {/* Logo */}
      <div className="px-4 py-4 flex items-center gap-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
        <div className="w-8 h-8 rounded-lg flex items-center justify-center"
          style={{ background: 'linear-gradient(135deg, #6366f1, #8b5cf6)', boxShadow: '0 0 20px rgba(99,102,241,0.4)' }}>
          <Bot size={16} color="white" />
        </div>
        <div>
          <h1 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>AutoAgent</h1>
          <div className="flex items-center gap-1">
            <Circle size={6} fill={isConnected ? '#10b981' : '#ef4444'} color={isConnected ? '#10b981' : '#ef4444'} />
            <span className="text-xs" style={{ color: 'var(--text-dim)' }}>{isConnected ? 'connected' : 'connecting...'}</span>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3 flex flex-col gap-4">
        {/* Session controls */}
        <div className="flex gap-2">
          <button onClick={onNewSession}
            className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg text-xs font-medium transition-all hover:opacity-90"
            style={{ background: 'var(--accent)', color: 'white' }}>
            <Plus size={13} /> New Session
          </button>
          <button onClick={() => onDeleteSession(sessionId)}
            className="px-3 py-2 rounded-lg text-xs transition-all"
            style={{ background: 'var(--bg-hover)', color: 'var(--text-dim)', border: '1px solid var(--border)' }}
            title="Clear session">
            <Trash2 size={13} />
          </button>
        </div>

        {/* Session ID */}
        <div className="px-3 py-2 rounded-lg" style={{ background: 'var(--bg-hover)', border: '1px solid var(--border)' }}>
          <p className="text-xs" style={{ color: 'var(--text-dim)' }}>Session</p>
          <p className="text-xs font-mono truncate mt-0.5" style={{ color: 'var(--text-secondary)' }}>{sessionId}</p>
        </div>

        {/* Example prompts */}
        <div>
          <button
            onClick={() => setShowPrompts(p => !p)}
            className="flex items-center gap-1.5 w-full text-left mb-2"
          >
            <Zap size={12} style={{ color: 'var(--accent)' }} />
            <span className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-dim)' }}>Quick Prompts</span>
            <ChevronRight size={12} style={{ color: 'var(--text-dim)', transform: showPrompts ? 'rotate(90deg)' : 'none', transition: 'transform 0.2s' }} />
          </button>
          {showPrompts && (
            <div className="flex flex-col gap-1">
              {EXAMPLE_PROMPTS.map((p, i) => (
                <button key={i}
                  onClick={() => window.dispatchEvent(new CustomEvent('use-prompt', { detail: p }))}
                  className="text-left px-2.5 py-2 rounded-lg text-xs transition-all hover:opacity-80"
                  style={{ background: 'var(--bg-hover)', color: 'var(--text-secondary)', border: '1px solid var(--border)' }}>
                  {p.slice(0, 60)}…
                </button>
              ))}
            </div>
          )}
        </div>

        {/* File upload */}
        <div>
          <div className="flex items-center gap-1.5 mb-2">
            <FileText size={12} style={{ color: 'var(--accent)' }} />
            <span className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-dim)' }}>Upload & Index</span>
          </div>
          <FileUploadPanel sessionId={sessionId} onFileIndexed={onFileIndexed} />
        </div>

        {/* Indexed docs */}
        {docs.length > 0 && (
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider mb-2" style={{ color: 'var(--text-dim)' }}>
              Indexed ({docs.length})
            </p>
            <div className="flex flex-col gap-1">
              {docs.map(doc => (
                <div key={doc} className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs"
                  style={{ background: 'var(--bg-hover)', border: '1px solid var(--border)' }}>
                  <FileText size={11} style={{ color: '#10b981' }} />
                  <span className="truncate" style={{ color: 'var(--text-secondary)' }}>{doc}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  )
}
