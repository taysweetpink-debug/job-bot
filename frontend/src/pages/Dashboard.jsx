import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

function StatCard({ label, value, sub, color = 'blue' }) {
  const colors = {
    blue:   'border-blue-500 text-blue-400',
    green:  'border-green-500 text-green-400',
    yellow: 'border-yellow-500 text-yellow-400',
    red:    'border-red-500 text-red-400',
    purple: 'border-purple-500 text-purple-400',
  }
  return (
    <div className={`bg-gray-900 border-t-2 ${colors[color]} rounded-xl p-5`}>
      <p className="text-gray-400 text-sm">{label}</p>
      <p className={`text-4xl font-bold mt-1 ${colors[color]}`}>{value}</p>
      {sub && <p className="text-gray-500 text-xs mt-1">{sub}</p>}
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState(null)
  const [apps, setApps] = useState([])
  const [serverOk, setServerOk] = useState(null)

  useEffect(() => {
    api.health().then(() => setServerOk(true)).catch(() => setServerOk(false))
    api.getStats().then(setStats).catch(() => {})
    api.getApplications('applied').then(d => setApps(d.applications || [])).catch(() => {})
  }, [])

  return (
    <div>
      <h2 className="text-3xl font-bold mb-1">Dashboard</h2>
      <p className="text-gray-500 mb-6">Your job application overview</p>

      {/* Server status */}
      {serverOk === false && (
        <div className="bg-yellow-900/40 border border-yellow-700 rounded-xl p-4 mb-6 text-yellow-300 text-sm">
          ⚠️ Server is waking up — this takes ~30 seconds on the free plan. Refresh in a moment.
        </div>
      )}
      {serverOk === null && (
        <div className="bg-gray-800 rounded-xl p-4 mb-6 text-gray-400 text-sm animate-pulse">
          Connecting to server...
        </div>
      )}

      {/* Stats */}
      {stats ? (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
          <StatCard label="Total Jobs Found" value={stats.total} color="blue" />
          <StatCard label="Qualified" value={stats.qualified} color="yellow" />
          <StatCard label="Approved" value={stats.approved} color="purple" />
          <StatCard label="Applied" value={stats.applied} sub={`+${stats.today} today`} color="green" />
          <StatCard label="Skipped / Failed" value={stats.skipped + stats.failed} color="red" />
        </div>
      ) : (
        <div className="grid grid-cols-5 gap-4 mb-8">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="bg-gray-800 rounded-xl p-5 h-24 animate-pulse" />
          ))}
        </div>
      )}

      {/* Daily limit bar */}
      {stats && (
        <div className="bg-gray-900 rounded-xl p-5 mb-8 border border-gray-800">
          <div className="flex justify-between text-sm mb-2">
            <span className="text-gray-400">Today's applications</span>
            <span className="text-white font-medium">{stats.today} / {stats.daily_limit}</span>
          </div>
          <div className="w-full bg-gray-700 rounded-full h-2">
            <div
              className="bg-blue-500 h-2 rounded-full transition-all"
              style={{ width: `${Math.min((stats.today / stats.daily_limit) * 100, 100)}%` }}
            />
          </div>
        </div>
      )}

      {/* Recent applied */}
      <div className="mb-6">
        <h3 className="text-lg font-semibold mb-4 text-gray-200">Recent Applications</h3>
        {apps.length === 0 ? (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-8 text-center">
            <p className="text-gray-500 mb-4">No applications yet.</p>
            <div className="flex flex-col gap-2 text-sm text-gray-400 max-w-xs mx-auto">
              <Link to="/setup" className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-lg">1. Upload Resume →</Link>
              <Link to="/search" className="bg-gray-700 hover:bg-gray-600 text-white px-4 py-2 rounded-lg">2. Run Job Search →</Link>
              <Link to="/review" className="bg-gray-700 hover:bg-gray-600 text-white px-4 py-2 rounded-lg">3. Review & Apply →</Link>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            {apps.slice(0, 8).map(({ application: a, job: j }) => (
              <div key={a.id} className="bg-gray-900 border border-gray-800 rounded-xl p-4 flex items-center justify-between">
                <div>
                  <p className="font-medium text-white">{j.title}</p>
                  <p className="text-sm text-gray-400">{j.company} · {j.location}</p>
                </div>
                <div className="text-right">
                  <span className="text-green-400 text-sm font-medium">✅ Applied</span>
                  {a.qualification_score && (
                    <p className="text-xs text-gray-500 mt-1">{Math.round(a.qualification_score * 100)}% match</p>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
