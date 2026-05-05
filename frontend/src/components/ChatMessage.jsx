import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Bot, User, AlertCircle } from 'lucide-react'
import { ToolBadgeList } from './ToolBadge'

function Avatar({ role }) {
  if (role === 'user') {
    return (
      <div className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0"
        style={{ background: 'linear-gradient(135deg, #6366f1, #8b5cf6)' }}>
        <User size={14} color="white" />
      </div>
    )
  }
  return (
    <div className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0"
      style={{ background: 'linear-gradient(135deg, #0ea5e9, #6366f1)', boxShadow: '0 0 16px rgba(99,102,241,0.3)' }}>
      <Bot size={14} color="white" />
    </div>
  )
}

/**
 * StreamingMessage — renders live token stream with blinking cursor.
 * Shows partial markdown as tokens arrive.
 */
export function StreamingMessage({ tokens, activeTools }) {
  return (
    <div className="flex gap-3 px-4 py-3 animate-fade-in">
      <Avatar role="assistant" />
      <div className="flex flex-col gap-2 max-w-[80%] items-start">
        <div className="rounded-2xl px-4 py-3"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border)' }}>
          {tokens ? (
            <div className="prose-agent">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{tokens}</ReactMarkdown>
              <span className="cursor-blink inline-block w-0.5 h-4 ml-0.5 align-middle"
                style={{ background: 'var(--accent)' }} />
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <span className="text-sm" style={{ color: 'var(--text-dim)' }}>
                {activeTools.length > 0 ? 'Running tools...' : 'Thinking...'}
              </span>
              <span className="flex gap-1">
                {[0, 1, 2].map(i => (
                  <span key={i} className="w-1.5 h-1.5 rounded-full"
                    style={{ background: 'var(--accent)', animation: `pulse 1.2s ease-in-out ${i * 0.2}s infinite` }} />
                ))}
              </span>
            </div>
          )}
        </div>
        {activeTools.length > 0 && <ToolBadgeList tools={activeTools} active />}
      </div>
    </div>
  )
}

export function ChatMessage({ message }) {
  const isUser  = message.role === 'user'
  const isError = message.type === 'error'

  return (
    <div className={`flex gap-3 px-4 py-3 animate-slide-up ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      <Avatar role={message.role} />
      <div className={`flex flex-col gap-2 max-w-[80%] ${isUser ? 'items-end' : 'items-start'}`}>
        {/* Bubble */}
        <div className="rounded-2xl px-4 py-3"
          style={{
            background: isError
              ? 'rgba(239,68,68,0.08)'
              : isUser
                ? 'linear-gradient(135deg, rgba(99,102,241,0.25), rgba(139,92,246,0.15))'
                : 'var(--bg-surface)',
            border: isError
              ? '1px solid rgba(239,68,68,0.3)'
              : isUser
                ? '1px solid rgba(99,102,241,0.3)'
                : '1px solid var(--border)',
          }}>
          {isError ? (
            <div className="flex items-center gap-2 text-red-400 text-sm">
              <AlertCircle size={14} /> {message.content}
            </div>
          ) : isUser ? (
            <p className="text-sm" style={{ color: 'var(--text-primary)' }}>{message.content}</p>
          ) : (
            <div className="prose-agent">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
            </div>
          )}
        </div>

        {/* Tool badges */}
        {message.tools_used?.length > 0 && <ToolBadgeList tools={message.tools_used} />}

        {/* Meta */}
        <div className="flex items-center gap-3 text-xs" style={{ color: 'var(--text-dim)' }}>
          <span>{new Date(message.timestamp).toLocaleTimeString()}</span>
          {message.iterations != null && (
            <span>{message.iterations} step{message.iterations !== 1 ? 's' : ''}</span>
          )}
        </div>
      </div>
    </div>
  )
}
