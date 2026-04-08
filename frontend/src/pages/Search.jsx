import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

function LogBox({ lines }) {
  const ref = useRef()
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight }, [lines])
  return (
    <div ref={ref} className="bg-black rounded-lg p-4 h-48 overflow-y-auto font-mono text-xs text-green-400 border border-gray-700">
      {lines.length === 0 ? <span className="text-gray-600">Waiting...</span> : lines.map((l, i) => <div key={i}>{l}</div>)}
    </div>
  )
}

function StepCard({ num, title, desc, active, done }) {
  return (
    <div className={`border rounded-xl p-5 transition-colors ${done ? 'border-green-700 bg-green-900/20' : active ? 'border-blue-600 bg-blue-900/20' : 'border-gray-800 bg-gray-900'}`}>
      <div className="flex items-center gap-3 mb-1">
        <span className={`text-2xl font-bold ${done ? 'text-green-400' : active ? 'text-blue-400' : 'text-gray-600'}`}>
          {done ? '✅' : active ? '⏳' : num}
        </span>
        <h3 className={`font-semibold ${done ? 'text-green-300' : active ? 'text-blue-300' : 'text-gray-400'}`}>{title}</h3>
      </div>
      <p className="text-sm text-gray-500 ml-9">{desc}</p>
    </div>
  )
}

export default function Search() {
  const [searchRunning, setSearchRunning] = useState(false)
  const [searchLog, setSearchLog] = useState([])
  const [searchDone, setSearchDone] = useState(false)

  const [qualifyRunning, setQualifyRunning] = useState(false)
  const [qualifyLog, setQualifyLog] = useState([])
  const [qualifyDone, setQualifyDone] = useState(false)

  const pollRef = useRef(null)

  function startPolling(statusFn, logSetter, runningSetter, doneSetter) {
    pollRef.current = setInterval(async () => {
      try {
        const d = await statusFn()
        logSetter(d.log || [])
        if (!d.running) {
          clearInterval(pollRef.current)
          runningSetter(false)
          doneSetter(true)
        }
      } catch {}
    }, 2000)
  }

  async function handleSearch() {
    setSearchRunning(true)
    setSearchLog([])
    setSearchDone(false)
    try {
      await api.startSearch()
      startPolling(api.searchStatus, setSearchLog, setSearchRunning, setSearchDone)
    } catch (err) {
      setSearchLog([`Error: ${err.message}`])
      setSearchRunning(false)
    }
  }

  async function handleQualify() {
    setQualifyRunning(true)
    setQualifyLog([])
    setQualifyDone(false)
    try {
      await api.startQualify()
      startPolling(api.qualifyStatus, setQualifyLog, setQualifyRunning, setQualifyDone)
    } catch (err) {
      setQualifyLog([`Error: ${err.message}`])
      setQualifyRunning(false)
    }
  }

  useEffect(() => () => clearInterval(pollRef.current), [])

  return (
    <div>
      <h2 className="text-3xl font-bold mb-1">Job Search</h2>
      <p className="text-gray-500 mb-6">Search job boards and qualify matches with AI</p>

      <div className="grid grid-cols-3 gap-4 mb-8">
        <StepCard num="1" title="Scrape Jobs" desc="Search Indeed & ZipRecruiter for openings" active={searchRunning} done={searchDone} />
        <StepCard num="2" title="AI Qualify" desc="Score each job against your resume (0–100%)" active={qualifyRunning} done={qualifyDone} />
        <StepCard num="3" title="Review & Apply" desc="Approve jobs and submit applications" active={false} done={false} />
      </div>

      {/* Step 1: Search */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 mb-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-semibold text-lg">Step 1: Scrape Jobs</h3>
            <p className="text-sm text-gray-500">Opens a headless browser and searches your configured job boards</p>
          </div>
          <button
            onClick={handleSearch}
            disabled={searchRunning}
            className="bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 disabled:cursor-not-allowed text-white font-medium px-6 py-2 rounded-lg transition-colors"
          >
            {searchRunning ? '⏳ Searching...' : '🚀 Run Job Search'}
          </button>
        </div>
        {(searchRunning || searchLog.length > 0) && <LogBox lines={searchLog} />}
        {searchDone && <p className="mt-3 text-green-400 text-sm">✅ Search complete! Run Step 2 to qualify the jobs.</p>}
      </div>

      {/* Step 2: Qualify */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-semibold text-lg">Step 2: AI Qualify + Cover Letters</h3>
            <p className="text-sm text-gray-500">Scores each job against your resume and generates tailored cover letters</p>
          </div>
          <button
            onClick={handleQualify}
            disabled={qualifyRunning}
            className="bg-purple-600 hover:bg-purple-500 disabled:bg-gray-700 disabled:cursor-not-allowed text-white font-medium px-6 py-2 rounded-lg transition-colors"
          >
            {qualifyRunning ? '⏳ Qualifying...' : '🤖 Qualify Jobs'}
          </button>
        </div>
        {(qualifyRunning || qualifyLog.length > 0) && <LogBox lines={qualifyLog} />}
        {qualifyDone && <p className="mt-3 text-green-400 text-sm">✅ Done! Go to <strong>Review</strong> to approve and apply.</p>}
      </div>
    </div>
  )
}
