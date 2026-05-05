import React, { useState, useRef, useEffect } from 'react'
import { Send, Square } from 'lucide-react'

export function ChatInput({ onSend, disabled, placeholder }) {
  const [value, setValue] = useState('')
  const textareaRef = useRef()

  useEffect(() => {
    const handler = (e) => setValue(e.detail)
    window.addEventListener('use-prompt', handler)
    return () => window.removeEventListener('use-prompt', handler)
  }, [])

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 180) + 'px'
  }, [value])

  const handleSend = () => {
    const trimmed = value.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setValue('')
    textareaRef.current.style.height = 'auto'
  }

  const handleKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="px-4 py-4" style={{ borderTop: '1px solid var(--border)', background: 'var(--bg-secondary)' }}>
      <div
        className="flex items-end gap-2 rounded-2xl px-4 py-2 transition-all"
        style={{
          background: 'var(--bg-surface)',
          border: `1px solid ${disabled ? 'var(--border)' : 'var(--border-bright)'}`,
          boxShadow: disabled ? 'none' : '0 0 0 1px rgba(45,212,191,0.08)',
        }}
      >
        <textarea
          ref={textareaRef}
          value={value}
          onChange={e => setValue(e.target.value)}
          onKeyDown={handleKey}
          disabled={disabled}
          placeholder={placeholder || "Ask the agent anything…"}
          rows={1}
          className="flex-1 bg-transparent resize-none outline-none text-sm py-1.5"
          style={{
            color: 'var(--text-primary)',
            caretColor: 'var(--accent)',
            lineHeight: '1.5',
          }}
        />
        <button
          onClick={handleSend}
          disabled={!value.trim() || disabled}
          className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0 mb-0.5 transition-all"
          style={{
            background: value.trim() && !disabled ? 'var(--accent)' : 'var(--bg-hover)',
            color: value.trim() && !disabled ? 'white' : 'var(--text-dim)',
            boxShadow: value.trim() && !disabled ? '0 0 12px rgba(45,212,191,0.22)' : 'none',
          }}
        >
          {disabled ? <Square size={14} /> : <Send size={14} />}
        </button>
      </div>
      <p className="text-center text-xs mt-2" style={{ color: 'var(--text-dim)' }}>
        Shift+Enter for new line · Enter to send
      </p>
    </div>
  )
}
