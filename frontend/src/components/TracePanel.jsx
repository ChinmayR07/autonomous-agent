import React, { useState } from 'react'
import { ChevronDown, ChevronRight, Brain, Wrench, CheckCircle, XCircle, Clock, Zap } from 'lucide-react'

const TOOL_COLORS = {
  web_browser:     '#06b6d4',
  file_reader:     '#f59e0b',
  python_executor: '#10b981',
  document_search: '#8b5cf6',
  github:          '#e2e8f0',
}

function PlannerStep({ step }) {
  const [open, setOpen] = useState(false)
  const isToolCall = step.decision === 'use_tools'

  return (
    <div className="rounded-lg overflow-hidden" style={{ border: '1px solid var(--border)', background: 'var(--bg-surface)' }}>
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-2 px-3 py-2.5 text-left hover:opacity-80 transition-opacity"
      >
        <div className="w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0"
          style={{ background: isToolCall ? 'rgba(99,102,241,0.2)' : 'rgba(16,185,129,0.15)' }}>
          <Brain size={12} color={isToolCall ? '#818cf8' : '#10b981'} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold" style={{ color: 'var(--text-primary)' }}>
              Step {step.step} — Planner
            </span>
            <span className="text-xs px-1.5 py-0.5 rounded-full font-mono"
              style={{
                background: isToolCall ? 'rgba(99,102,241,0.15)' : 'rgba(16,185,129,0.1)',
                color: isToolCall ? '#818cf8' : '#10b981',
              }}>
              {isToolCall ? `use ${step.tool_calls?.map(t => t.tool).join(', ')}` : 'respond'}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <Clock size={10} style={{ color: 'var(--text-dim)' }} />
          <span className="text-xs font-mono" style={{ color: 'var(--text-dim)' }}>{step.elapsed_s}s</span>
          {open ? <ChevronDown size={12} style={{ color: 'var(--text-dim)' }} /> : <ChevronRight size={12} style={{ color: 'var(--text-dim)' }} />}
        </div>
      </button>

      {open && (
        <div className="px-3 pb-3 border-t" style={{ borderColor: 'var(--border)' }}>
          {isToolCall && step.tool_calls?.map((tc, i) => (
            <div key={i} className="mt-2 rounded p-2" style={{ background: 'var(--bg-hover)' }}>
              <span className="text-xs font-mono font-bold" style={{ color: TOOL_COLORS[tc.tool] || '#6366f1' }}>
                {tc.tool}
              </span>
              <pre className="text-xs mt-1 overflow-x-auto" style={{ color: 'var(--text-secondary)' }}>
                {JSON.stringify(tc.args, null, 2)}
              </pre>
            </div>
          ))}
          {!isToolCall && step.response_preview && (
            <p className="text-xs mt-2 italic" style={{ color: 'var(--text-dim)' }}>
              "{step.response_preview}"
            </p>
          )}
        </div>
      )}
    </div>
  )
}

function ToolStep({ step }) {
  const [open, setOpen] = useState(false)
  const color = TOOL_COLORS[step.tool] || '#6366f1'
  const isError = step.status === 'error'

  return (
    <div className="rounded-lg overflow-hidden ml-4"
      style={{ border: `1px solid ${isError ? 'rgba(239,68,68,0.3)' : 'rgba(255,255,255,0.06)'}`, background: 'var(--bg-hover)' }}>
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-2 px-3 py-2 text-left hover:opacity-80 transition-opacity"
      >
        <Wrench size={11} color={color} className="flex-shrink-0" />
        <span className="text-xs font-mono font-semibold flex-1" style={{ color }}>
          {step.tool}
        </span>
        {isError
          ? <XCircle size={12} color="#ef4444" />
          : <CheckCircle size={12} color="#10b981" />
        }
        {open ? <ChevronDown size={11} style={{ color: 'var(--text-dim)' }} /> : <ChevronRight size={11} style={{ color: 'var(--text-dim)' }} />}
      </button>

      {open && (
        <div className="px-3 pb-2.5 border-t" style={{ borderColor: 'var(--border)' }}>
          {step.args && Object.keys(step.args).length > 0 && (
            <div className="mt-2">
              <p className="text-xs font-semibold mb-1" style={{ color: 'var(--text-dim)' }}>Input</p>
              <pre className="text-xs overflow-x-auto p-2 rounded" style={{ background: 'var(--bg-surface)', color: 'var(--text-secondary)' }}>
                {JSON.stringify(step.args, null, 2)}
              </pre>
            </div>
          )}
          {step.output_preview && (
            <div className="mt-2">
              <p className="text-xs font-semibold mb-1" style={{ color: 'var(--text-dim)' }}>Output</p>
              <pre className="text-xs overflow-x-auto p-2 rounded whitespace-pre-wrap"
                style={{ background: 'var(--bg-surface)', color: isError ? '#fca5a5' : 'var(--text-secondary)' }}>
                {step.output_preview}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function TracePanel({ trace, isThinking, liveEvents }) {
  if (!trace?.length && !liveEvents?.length && !isThinking) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 px-6 text-center">
        <div className="w-10 h-10 rounded-xl flex items-center justify-center"
          style={{ background: 'rgba(99,102,241,0.1)', border: '1px solid rgba(99,102,241,0.2)' }}>
          <Zap size={18} style={{ color: 'var(--accent)' }} />
        </div>
        <p className="text-sm font-medium" style={{ color: 'var(--text-secondary)' }}>Execution Trace</p>
        <p className="text-xs" style={{ color: 'var(--text-dim)' }}>
          Send a message to see the agent's step-by-step reasoning, tool calls, and outputs here.
        </p>
      </div>
    )
  }

  // Merge completed trace + live events
  const allSteps = [...(trace || []), ...(liveEvents || [])]

  const plannerCount = allSteps.filter(s => s.type === 'planner').length
  const toolCount    = allSteps.filter(s => s.type === 'tool_call').length
  const errorCount   = allSteps.filter(s => s.status === 'error').length

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header stats */}
      <div className="flex items-center gap-3 px-4 py-3 flex-shrink-0"
        style={{ borderBottom: '1px solid var(--border)' }}>
        <span className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-dim)' }}>
          Trace
        </span>
        <div className="flex gap-2 ml-auto">
          {[
            { label: 'steps', val: plannerCount, color: '#818cf8' },
            { label: 'tools', val: toolCount,    color: '#06b6d4' },
            ...(errorCount ? [{ label: 'errors', val: errorCount, color: '#ef4444' }] : []),
          ].map(({ label, val, color }) => (
            <span key={label} className="text-xs px-2 py-0.5 rounded-full font-mono"
              style={{ background: `${color}18`, color, border: `1px solid ${color}30` }}>
              {val} {label}
            </span>
          ))}
          {isThinking && (
            <span className="text-xs px-2 py-0.5 rounded-full font-mono animate-pulse"
              style={{ background: 'rgba(99,102,241,0.15)', color: '#818cf8', border: '1px solid rgba(99,102,241,0.3)' }}>
              live
            </span>
          )}
        </div>
      </div>

      {/* Steps list */}
      <div className="flex-1 overflow-y-auto px-3 py-3 flex flex-col gap-2">
        {allSteps.map((step, i) => (
          step.type === 'planner'
            ? <PlannerStep key={i} step={step} />
            : <ToolStep   key={i} step={step} />
        ))}

        {isThinking && (
          <div className="flex items-center gap-2 px-3 py-2 rounded-lg ml-4"
            style={{ background: 'var(--bg-hover)', border: '1px solid var(--border)' }}>
            <div className="flex gap-1">
              {[0,1,2].map(i => (
                <span key={i} className="w-1.5 h-1.5 rounded-full"
                  style={{ background: 'var(--accent)', animation: `pulse 1.2s ease-in-out ${i*0.2}s infinite` }} />
              ))}
            </div>
            <span className="text-xs" style={{ color: 'var(--text-dim)' }}>working…</span>
          </div>
        )}
      </div>
    </div>
  )
}
