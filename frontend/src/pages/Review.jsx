import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

function ScoreBadge({ score }) {
  if (score === null || score === undefined) return null
  const pct = Math.round(score * 100)
  const color = pct >= 85 ? 'bg-green-900/50 text-green-300 border-green-700'
    : pct >= 70 ? 'bg-yellow-900/50 text-yellow-300 border-yellow-700'
    : 'bg-red-900/50 text-red-300 border-red-700'
  return <span className={`text-xs font-bold px-2 py-1 rounded-full border ${color}`}>{pct}% match</span>
}

function JobCard({ item, onApprove, onSkip, onApply, onCoverLetterChange }) {
  const { application: a, job: j } = item
  const [expanded, setExpanded] = useState(false)
  const [cl, setCl] = useState(a.cover_letter_text || '')
  const [saving, setSaving] = useState(false)

  async function saveCl() {
    setSaving(true)
    await api.saveCoverLetter(a.id, cl)
    setSaving(false)
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-semibold text-white truncate">{j.title}</h3>
            <ScoreBadge score={a.qualification_score} />
            {j.quick_apply && <span className="text-xs bg-blue-900/50 text-blue-300 border border-blue-700 px-2 py-0.5 rounded-full">⚡ Quick Apply</span>}
          </div>
          <p className="text-sm text-gray-400 mt-0.5">{j.company} · {j.location}</p>
          {j.salary_range && <p className="text-xs text-gray-500 mt-0.5">💰 {j.salary_range}</p>}
        </div>
        <a href={j.apply_url} target="_blank" rel="noreferrer" className="text-xs text-blue-400 hover:underline shrink-0">View job ↗</a>
      </div>

      {/* AI reasoning */}
      {a.qualification_notes && (
        <div className="bg-gray-800 rounded-lg p-3 text-sm">
          <p className="text-gray-300">{a.qualification_notes.reasoning}</p>
          {a.qualification_notes.matching_skills?.length > 0 && (
            <p className="text-green-400 text-xs mt-1">✅ {a.qualification_notes.matching_skills.join(', ')}</p>
          )}
          {a.qualification_notes.missing_skills?.length > 0 && (
            <p className="text-red-400 text-xs mt-1">❌ Missing: {a.qualification_notes.missing_skills.join(', ')}</p>
          )}
        </div>
      )}

      {/* Cover letter */}
      <details>
        <summary className="text-sm text-blue-400 cursor-pointer hover:text-blue-300">Cover Letter (click to view/edit)</summary>
        <div className="mt-2 space-y-2">
          <textarea
            value={cl}
            onChange={e => setCl(e.target.value)}
            rows={8}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm resize-none focus:outline-none focus:border-blue-500"
          />
          <button onClick={saveCl} disabled={saving} className="text-xs bg-gray-700 hover:bg-gray-600 text-white px-3 py-1 rounded-lg">
            {saving ? 'Saving...' : 'Save edits'}
          </button>
        </div>
      </details>

      {/* Actions */}
      <div className="flex gap-2 pt-1">
        {a.status === 'qualified' && (
          <button onClick={() => onApprove(a.id)} className="bg-green-700 hover:bg-green-600 text-white text-sm px-4 py-2 rounded-lg">✅ Approve</button>
        )}
        {a.status === 'approved' && (
          <button onClick={() => onApply(a.id)} className="bg-blue-600 hover:bg-blue-500 text-white text-sm px-4 py-2 rounded-lg">🚀 Apply Now</button>
        )}
        <button onClick={() => onSkip(a.id)} className="bg-gray-700 hover:bg-gray-600 text-white text-sm px-4 py-2 rounded-lg">❌ Skip</button>
      </div>
    </div>
  )
}

function LogBox({ lines }) {
  const ref = useRef()
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight }, [lines])
  return (
    <div ref={ref} className="bg-black rounded-lg p-3 h-32 overflow-y-auto font-mono text-xs text-green-400 border border-gray-700">
      {lines.map((l, i) => <div key={i}>{l}</div>)}
    </div>
  )
}

export default function Review() {
  const [tab, setTab] = useState('qualified')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [bulkRunning, setBulkRunning] = useState(false)
  const [bulkLog, setBulkLog] = useState([])
  const pollRef = useRef()

  async function load(status) {
    setLoading(true)
    const d = await api.getApplications(status)
    setItems(d.applications || [])
    setLoading(false)
  }

  useEffect(() => { load(tab) }, [tab])

  async function approve(id) {
    await api.setStatus(id, 'approved')
    setItems(prev => prev.filter(i => i.application.id !== id))
  }

  async function skip(id) {
    await api.setStatus(id, 'skipped')
    setItems(prev => prev.filter(i => i.application.id !== id))
  }

  async function applyOne(id) {
    await api.applyOne(id)
    setItems(prev => prev.filter(i => i.application.id !== id))
  }

  async function approveAll() {
    await Promise.all(items.map(i => api.setStatus(i.application.id, 'approved')))
    setItems([])
  }

  async function bulkApply() {
    setBulkRunning(true)
    setBulkLog([])
    await api.applyBulk()
    pollRef.current = setInterval(async () => {
      const d = await api.applyStatus()
      setBulkLog(d.log || [])
      if (!d.running) {
        clearInterval(pollRef.current)
        setBulkRunning(false)
        load('approved')
      }
    }, 2000)
  }

  useEffect(() => () => clearInterval(pollRef.current), [])

  const tabs = [
    { key: 'qualified', label: '🟡 Qualified' },
    { key: 'approved',  label: '👍 Approved' },
    { key: 'skipped',   label: '⏭️ Skipped' },
  ]

  return (
    <div>
      <h2 className="text-3xl font-bold mb-1">Review & Apply</h2>
      <p className="text-gray-500 mb-6">Approve qualified jobs and submit your applications</p>

      <div className="flex gap-2 mb-6">
        {tabs.map(t => (
          <button key={t.key} onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${tab === t.key ? 'bg-blue-600 text-white' : 'text-gray-400 hover:text-white hover:bg-gray-800'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Bulk actions */}
      {tab === 'qualified' && items.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-4 flex items-center gap-3">
          <button onClick={approveAll} className="bg-green-700 hover:bg-green-600 text-white text-sm px-4 py-2 rounded-lg">
            ✅ Approve All ({items.length})
          </button>
          <span className="text-gray-500 text-sm">or review each one below</span>
        </div>
      )}
      {tab === 'approved' && items.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-4 space-y-3">
          <div className="flex items-center gap-3">
            <button onClick={bulkApply} disabled={bulkRunning}
              className="bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 text-white text-sm px-4 py-2 rounded-lg">
              {bulkRunning ? '⏳ Applying...' : `🚀 Apply to All (${items.length})`}
            </button>
            <span className="text-gray-500 text-sm">or apply individually below</span>
          </div>
          {bulkLog.length > 0 && <LogBox lines={bulkLog} />}
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => <div key={i} className="bg-gray-900 rounded-xl h-32 animate-pulse" />)}
        </div>
      ) : items.length === 0 ? (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-10 text-center text-gray-500">
          {tab === 'qualified' && 'No qualified jobs yet. Run a search first.'}
          {tab === 'approved' && 'No approved jobs. Approve some from the Qualified tab.'}
          {tab === 'skipped' && 'No skipped jobs.'}
        </div>
      ) : (
        <div className="space-y-4">
          {items.map(item => (
            <JobCard
              key={item.application.id}
              item={item}
              onApprove={approve}
              onSkip={skip}
              onApply={applyOne}
            />
          ))}
        </div>
      )}
    </div>
  )
}
