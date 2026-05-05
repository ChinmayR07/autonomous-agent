import React from 'react'
import { Globe, FileText, Code, Search, Github, Cpu } from 'lucide-react'

const TOOL_META = {
  web_browser:      { icon: Globe,    label: 'Web Browser',  color: '#06b6d4' },
  file_reader:      { icon: FileText, label: 'File Reader',  color: '#f59e0b' },
  python_executor:  { icon: Code,     label: 'Python',       color: '#10b981' },
  document_search:  { icon: Search,   label: 'RAG Search',   color: '#8b5cf6' },
  github:           { icon: Github,   label: 'GitHub',       color: '#e2e8f0' },
}

export function ToolBadge({ tool, active = false }) {
  const meta = TOOL_META[tool] || { icon: Cpu, label: tool, color: '#6366f1' }
  const Icon = meta.icon

  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono font-medium border transition-all"
      style={{
        color: meta.color,
        borderColor: active ? meta.color : 'rgba(255,255,255,0.1)',
        background: active ? `${meta.color}18` : 'transparent',
        boxShadow: active ? `0 0 12px ${meta.color}30` : 'none',
      }}>
      <Icon size={11} />
      {meta.label}
      {active && <span className="w-1.5 h-1.5 rounded-full animate-pulse" style={{ background: meta.color }} />}
    </span>
  )
}

export function ToolBadgeList({ tools, active = false }) {
  if (!tools?.length) return null
  return (
    <div className="flex flex-wrap gap-1.5">
      {tools.map(t => <ToolBadge key={t} tool={t} active={active} />)}
    </div>
  )
}
