import React, { useEffect, useState, useRef } from 'react'
import { Upload, FileText, X, CheckCircle, AlertCircle, Loader } from 'lucide-react'
import { uploadFile } from '../hooks/useAgent'

function FileItem({ file }) {
  const icons = { done: CheckCircle, error: AlertCircle, uploading: Loader }
  const colors = { done: '#10b981', error: '#ef4444', uploading: '#6366f1' }
  const Icon = icons[file.status] || FileText
  const color = colors[file.status] || 'var(--text-dim)'

  return (
    <div className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs"
      style={{ background: 'var(--bg-hover)', border: '1px solid var(--border)' }}>
      <Icon size={13} color={color} className={file.status === 'uploading' ? 'animate-spin' : ''} />
      <span className="truncate flex-1" style={{ color: 'var(--text-secondary)' }}>{file.name}</span>
      {file.status === 'done' && (
        <span style={{ color: '#10b981' }}>indexed</span>
      )}
      {file.status === 'error' && (
        <span style={{ color: '#ef4444' }}>failed</span>
      )}
    </div>
  )
}

export function FileUploadPanel({ sessionId, onFileIndexed }) {
  const [files, setFiles] = useState([])
  const [isDragging, setIsDragging] = useState(false)
  const inputRef = useRef()

  useEffect(() => {
    setFiles([])
  }, [sessionId])

  const handleFiles = async (fileList) => {
    const newFiles = Array.from(fileList).map(f => ({
      id: Math.random().toString(36).slice(2),
      name: f.name,
      status: 'uploading',
      file: f,
    }))
    setFiles(prev => [...prev, ...newFiles])

    for (const item of newFiles) {
      try {
        const result = await uploadFile(item.file, sessionId)
        setFiles(prev => prev.map(f => f.id === item.id ? { ...f, status: 'done', result } : f))
        onFileIndexed?.(result)
      } catch (err) {
        setFiles(prev => prev.map(f => f.id === item.id ? { ...f, status: 'error' } : f))
      }
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Drop zone */}
      <div
        className="relative rounded-xl border-2 border-dashed p-5 text-center cursor-pointer transition-all"
        style={{
          borderColor: isDragging ? 'var(--accent)' : 'var(--border)',
          background: isDragging ? 'rgba(99,102,241,0.05)' : 'transparent',
        }}
        onClick={() => inputRef.current?.click()}
        onDragOver={e => { e.preventDefault(); setIsDragging(true) }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={e => { e.preventDefault(); setIsDragging(false); handleFiles(e.dataTransfer.files) }}
      >
        <Upload size={20} style={{ color: 'var(--accent)', margin: '0 auto 8px' }} />
        <p className="text-xs" style={{ color: 'var(--text-secondary)' }}>
          Drop files or <span style={{ color: 'var(--accent)' }}>click to upload</span>
        </p>
        <p className="text-xs mt-1" style={{ color: 'var(--text-dim)' }}>PDF, TXT, CSV, JSON, DOCX</p>
        <input ref={inputRef} type="file" multiple hidden
          accept=".pdf,.txt,.csv,.json,.docx,.md"
          onChange={e => handleFiles(e.target.files)} />
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="flex flex-col gap-1.5 max-h-40 overflow-y-auto">
          {files.map(f => <FileItem key={f.id} file={f} />)}
        </div>
      )}
    </div>
  )
}
