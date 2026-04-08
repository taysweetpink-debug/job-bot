import { useEffect, useState } from 'react'
import { api } from '../api.js'

const STATUS_STYLE = {
  applied:   'bg-green-900/50 text-green-300 border-green-700',
  approved:  'bg-blue-900/50 text-blue-300 border-blue-700',
  qualified: 'bg-yellow-900/50 text-yellow-300 border-yellow-700',
  skipped:   'bg-gray-800 text-gray-400 border-gray-600',
  failed:    'bg-red-900/50 text-red-300 border-red-700',
  manual:    'bg-orange-900/50 text-orange-300 border-orange-700',
  applying:  'bg-purple-900/50 text-purple-300 border-purple-700',
  pending:   'bg-gray-800 text-gray-500 border-gray-700',
}

const STATUS_EMOJI = {
  applied: '✅', approved: '👍', qualified: '🟡',
  skipped: '⏭️', failed: '❌', manual: '🖐️',
  applying: '⏳', pending: '⚪',
}

export default function History() {
  const [all, setAll] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    api.getApplications().then(d => {
      setAll(d.applications || [])
      setLoading(false)
    })
  }, [])

  const filtered = all.filter(({ application: a, job: j }) => {
    if (filter && a.status !== filter) return false
    if (search && !j.company.toLowerCase().includes(search.toLowerCase()) &&
        !j.title.toLowerCase().includes(search.toLowerCase())) return false
    return true
  })

  async function reApprove(id) {
    await api.setStatus(id, 'approved')
    setAll(prev => prev.map(i => i.application.id === id ? { ...i, application: { ...i.application, status: 'approved' } } : i))
  }

  return (
    <div>
      <h2 className="text-3xl font-bold mb-1">Application History</h2>
      <p className="text-gray-500 mb-6">Track all your job applications in one place</p>

      {/* Filters */}
      <div className="flex gap-3 mb-6 flex-wrap">
        <input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search company or title..."
          className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500 w-64"
        />
        <select
          value={filter}
          onChange={e => setFilter(e.target.value)}
          className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
        >
          <option value="">All statuses</option>
          {['applied','approved','qualified','skipped','failed','manual'].map(s => (
            <option key={s} value={s}>{STATUS_EMOJI[s]} {s}</option>
          ))}
        </select>
        <span className="text-sm text-gray-500 self-center">{filtered.length} results</span>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => <div key={i} className="bg-gray-900 rounded-xl h-16 animate-pulse" />)}
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-10 text-center text-gray-500">
          No applications found.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map(({ application: a, job: j }) => (
            <details key={a.id} className="bg-gray-900 border border-gray-800 rounded-xl group">
              <summary className="flex items-center justify-between p-4 cursor-pointer list-none hover:bg-gray-800/50 rounded-xl">
                <div className="flex items-center gap-3 min-w-0">
                  <span className={`text-xs font-semibold px-2 py-1 rounded-full border shrink-0 ${STATUS_STYLE[a.status] || ''}`}>
                    {STATUS_EMOJI[a.status]} {a.status}
                  </span>
                  <div className="min-w-0">
                    <p className="font-medium text-white truncate">{j.title}</p>
                    <p className="text-sm text-gray-400">{j.company} · {j.location}</p>
                  </div>
                </div>
                <div className="flex items-center gap-4 shrink-0">
                  {a.qualification_score != null && (
                    <span className="text-sm text-gray-400">{Math.round(a.qualification_score * 100)}%</span>
                  )}
                  <span className="text-xs text-gray-600">
                    {new Date(a.created_at).toLocaleDateString()}
                  </span>
                </div>
              </summary>

              <div className="px-4 pb-4 pt-2 border-t border-gray-800 space-y-3">
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-gray-500">Source</p>
                    <p className="capitalize">{j.source}</p>
                  </div>
                  {j.salary_range && <div><p className="text-gray-500">Salary</p><p>{j.salary_range}</p></div>}
                  {a.applied_at && <div><p className="text-gray-500">Applied</p><p>{new Date(a.applied_at).toLocaleString()}</p></div>}
                  <div>
                    <a href={j.apply_url} target="_blank" rel="noreferrer" className="text-blue-400 hover:underline text-sm">View job ↗</a>
                  </div>
                </div>

                {a.qualification_notes?.reasoning && (
                  <div className="bg-gray-800 rounded-lg p-3 text-sm text-gray-300">
                    {a.qualification_notes.reasoning}
                  </div>
                )}

                {a.cover_letter_text && (
                  <details>
                    <summary className="text-sm text-blue-400 cursor-pointer">Cover Letter</summary>
                    <pre className="mt-2 text-xs text-gray-400 whitespace-pre-wrap bg-gray-800 rounded-lg p-3">{a.cover_letter_text}</pre>
                  </details>
                )}

                {a.error_message && (
                  <div className="bg-red-900/30 border border-red-700 rounded-lg p-3 text-sm text-red-300">
                    Error: {a.error_message}
                  </div>
                )}

                {(a.status === 'skipped' || a.status === 'failed') && (
                  <button onClick={() => reApprove(a.id)} className="text-sm bg-gray-700 hover:bg-gray-600 text-white px-3 py-1 rounded-lg">
                    Re-approve this job
                  </button>
                )}
              </div>
            </details>
          ))}
        </div>
      )}
    </div>
  )
}
