import React, { useState, useEffect } from 'react'
import { Bot, Plus, Trash2, FileText, ChevronRight, Zap, Circle, Edit3, Check, X, MessageSquare } from 'lucide-react'
import { FileUploadPanel } from './FileUpload'
import { fetchDocuments } from '../hooks/useAgent'

const EXAMPLE_PROMPTS = [
  "Search for the latest OpenAI GPT pricing and summarize differences from Claude.",
  "What are the top 5 trending GitHub repos today?",
  "Read the uploaded PDF and give me a 3-bullet summary.",
  "Find AWS S3 storage pricing and create a comparison table.",
  "Search LinkedIn for senior ML engineer jobs in NYC.",
]

export function Sidebar({
  sessionId,
  sessions,
  chatNames,
  chatName,
  onRenameChat,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  isConnected,
  indexedDocs,
  onFileIndexed,
}) {
  const [docs, setDocs] = useState([])
  const [showPrompts, setShowPrompts] = useState(true)
  const [isRenaming, setIsRenaming] = useState(false)
  const [draftName, setDraftName] = useState(chatName)

  useEffect(() => {
    fetchDocuments(sessionId).then(d => setDocs(d.documents || [])).catch(() => {})
  }, [indexedDocs, sessionId])

  useEffect(() => {
    if (!isRenaming) setDraftName(chatName)
  }, [chatName, isRenaming])

  const saveRename = () => {
    onRenameChat(draftName)
    setIsRenaming(false)
  }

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
            <Plus size={13} /> New Chat
          </button>
          <button onClick={() => onDeleteSession(sessionId)}
            className="px-3 py-2 rounded-lg text-xs transition-all"
            style={{ background: 'var(--bg-hover)', color: 'var(--text-dim)', border: '1px solid var(--border)' }}
            title="Clear chat">
            <Trash2 size={13} />
          </button>
        </div>

        {/* Chats */}
        {sessions.length > 0 && (
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider mb-2 px-1" style={{ color: 'var(--text-dim)' }}>
              Chats
            </p>
            <div className="flex flex-col gap-1">
              {sessions.map(id => {
                const active = id === sessionId
                return (
                  <div key={id}
                    className="group flex items-center gap-1 rounded-lg"
                    style={{
                      background: active ? 'rgba(99,102,241,0.15)' : 'var(--bg-hover)',
                      border: active ? '1px solid rgba(99,102,241,0.3)' : '1px solid var(--border)',
                    }}>
                    <button
                      onClick={() => onSelectSession(id)}
                      className="min-w-0 flex-1 flex items-center gap-2 px-2.5 py-2 text-left text-xs transition-all hover:opacity-80"
                      title={chatNames[id] || 'New chat'}>
                      <MessageSquare size={12} style={{ color: active ? 'var(--accent-bright)' : 'var(--text-dim)' }} />
                      <span className="truncate" style={{ color: active ? 'var(--text-primary)' : 'var(--text-secondary)' }}>
                        {chatNames[id] || 'New chat'}
                      </span>
                    </button>
                    <button
                      onClick={() => onDeleteSession(id)}
                      className="mr-1 p-1 rounded opacity-0 group-hover:opacity-100 transition-all hover:opacity-80"
                      style={{ color: 'var(--text-dim)', background: 'var(--bg-surface)' }}
                      title="Delete chat">
                      <Trash2 size={11} />
                    </button>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {/* Chat name */}
        <div className="px-3 py-2 rounded-lg" style={{ background: 'var(--bg-hover)', border: '1px solid var(--border)' }}>
          <div className="flex items-center gap-2">
            {isRenaming ? (
              <>
                <input
                  value={draftName}
                  onChange={(e) => setDraftName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') saveRename()
                    if (e.key === 'Escape') setIsRenaming(false)
                  }}
                  autoFocus
                  className="min-w-0 flex-1 rounded px-2 py-1 text-xs outline-none"
                  style={{ background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border)' }}
                  aria-label="Chat name"
                />
                <button onClick={saveRename}
                  className="p-1 rounded transition-all hover:opacity-80"
                  style={{ color: '#10b981', background: 'var(--bg-surface)' }}
                  title="Save chat name">
                  <Check size={12} />
                </button>
                <button onClick={() => setIsRenaming(false)}
                  className="p-1 rounded transition-all hover:opacity-80"
                  style={{ color: 'var(--text-dim)', background: 'var(--bg-surface)' }}
                  title="Cancel rename">
                  <X size={12} />
                </button>
              </>
            ) : (
              <>
                <div className="min-w-0 flex-1">
                  <p className="text-xs" style={{ color: 'var(--text-dim)' }}>Chat</p>
                  <p className="text-sm font-medium truncate mt-0.5" style={{ color: 'var(--text-secondary)' }}>{chatName}</p>
                </div>
                <button onClick={() => setIsRenaming(true)}
                  className="p-1.5 rounded transition-all hover:opacity-80"
                  style={{ color: 'var(--text-dim)', background: 'var(--bg-surface)', border: '1px solid var(--border)' }}
                  title="Rename chat">
                  <Edit3 size={12} />
                </button>
              </>
            )}
          </div>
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
