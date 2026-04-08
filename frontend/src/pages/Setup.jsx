import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

function Tab({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
        active ? 'bg-blue-600 text-white' : 'text-gray-400 hover:text-white hover:bg-gray-800'
      }`}
    >
      {children}
    </button>
  )
}

export default function Setup() {
  const [tab, setTab] = useState('resume')
  const [resume, setResume] = useState(null)
  const [config, setConfig] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadMsg, setUploadMsg] = useState(null)
  const [saving, setSaving] = useState(false)
  const [saveMsg, setSaveMsg] = useState(null)
  const [skills, setSkills] = useState('')
  const fileRef = useRef()

  useEffect(() => {
    api.getResume().then(d => {
      if (d.resume) {
        setResume(d.resume)
        setSkills((d.resume.parsed?.skills || []).join('\n'))
      }
    })
    api.getConfig().then(setConfig)
  }, [])

  async function handleUpload(e) {
    e.preventDefault()
    const file = fileRef.current?.files[0]
    if (!file) return
    setUploading(true)
    setUploadMsg(null)
    try {
      const form = new FormData()
      form.append('file', file)
      const data = await api.uploadResume(form)
      setResume(data.resume)
      setSkills((data.resume.parsed?.skills || []).join('\n'))
      setUploadMsg({ ok: true, text: `Parsed successfully! Found ${data.resume.parsed?.skills?.length || 0} skills.` })
    } catch (err) {
      setUploadMsg({ ok: false, text: err.message })
    } finally {
      setUploading(false)
    }
  }

  async function handleSaveSkills() {
    const skillList = skills.split('\n').map(s => s.trim()).filter(Boolean)
    await api.updateSkills(skillList)
    setResume(r => ({ ...r, parsed: { ...r.parsed, skills: skillList } }))
    setSaveMsg('Skills saved!')
    setTimeout(() => setSaveMsg(null), 2000)
  }

  async function handleSaveConfig(e) {
    e.preventDefault()
    setSaving(true)
    try {
      await api.saveConfig(config)
      setSaveMsg('Settings saved!')
    } catch (err) {
      setSaveMsg('Error: ' + err.message)
    } finally {
      setSaving(false)
      setTimeout(() => setSaveMsg(null), 2000)
    }
  }

  function cfgSet(path, val) {
    setConfig(c => {
      const next = structuredClone(c)
      const keys = path.split('.')
      let obj = next
      for (let i = 0; i < keys.length - 1; i++) obj = obj[keys[i]]
      obj[keys[keys.length - 1]] = val
      return next
    })
  }

  return (
    <div>
      <h2 className="text-3xl font-bold mb-1">Setup</h2>
      <p className="text-gray-500 mb-6">Upload your resume and configure your job search</p>

      <div className="flex gap-2 mb-6">
        <Tab active={tab === 'resume'} onClick={() => setTab('resume')}>📄 Resume</Tab>
        <Tab active={tab === 'search'} onClick={() => setTab('search')}>🔍 Search Settings</Tab>
        <Tab active={tab === 'advanced'} onClick={() => setTab('advanced')}>⚙️ Advanced</Tab>
      </div>

      {/* ── Resume Tab ── */}
      {tab === 'resume' && (
        <div className="space-y-6">
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <h3 className="font-semibold text-lg mb-4">Upload Resume</h3>
            <form onSubmit={handleUpload} className="space-y-4">
              <label className="block w-full border-2 border-dashed border-gray-700 rounded-xl p-8 text-center cursor-pointer hover:border-blue-500 transition-colors">
                <input ref={fileRef} type="file" accept=".pdf,.docx,.doc" className="hidden" />
                <p className="text-4xl mb-2">📎</p>
                <p className="text-gray-300 font-medium">Click to select your resume</p>
                <p className="text-gray-500 text-sm mt-1">PDF or DOCX supported</p>
              </label>
              <button
                type="submit"
                disabled={uploading}
                className="w-full bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 disabled:cursor-not-allowed text-white font-medium py-3 rounded-xl transition-colors"
              >
                {uploading ? '⏳ Parsing with AI...' : '🤖 Parse Resume with AI'}
              </button>
            </form>
            {uploadMsg && (
              <div className={`mt-4 p-3 rounded-lg text-sm ${uploadMsg.ok ? 'bg-green-900/40 text-green-300 border border-green-700' : 'bg-red-900/40 text-red-300 border border-red-700'}`}>
                {uploadMsg.text}
              </div>
            )}
          </div>

          {resume && (
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-4">
              <h3 className="font-semibold text-lg">Current Resume: <span className="text-blue-400">{resume.filename}</span></h3>
              <div className="grid grid-cols-3 gap-4 text-sm">
                <div><p className="text-gray-500">Name</p><p className="font-medium">{resume.parsed?.name || '—'}</p></div>
                <div><p className="text-gray-500">Email</p><p className="font-medium">{resume.parsed?.email || '—'}</p></div>
                <div><p className="text-gray-500">Experience</p><p className="font-medium">{resume.parsed?.years_of_experience ?? '—'} years</p></div>
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-2">Skills (edit and save)</label>
                <textarea
                  value={skills}
                  onChange={e => setSkills(e.target.value)}
                  rows={8}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm font-mono resize-none focus:outline-none focus:border-blue-500"
                />
                <div className="flex items-center gap-3 mt-2">
                  <button onClick={handleSaveSkills} className="bg-green-700 hover:bg-green-600 text-white text-sm px-4 py-2 rounded-lg">
                    Save Skills
                  </button>
                  {saveMsg && <span className="text-green-400 text-sm">{saveMsg}</span>}
                </div>
              </div>

              {resume.parsed?.experience?.length > 0 && (
                <details className="cursor-pointer">
                  <summary className="text-sm text-gray-400 hover:text-white">Work Experience</summary>
                  <div className="mt-3 space-y-3">
                    {resume.parsed.experience.map((e, i) => (
                      <div key={i} className="bg-gray-800 rounded-lg p-3 text-sm">
                        <p className="font-medium text-white">{e.title} @ {e.company}</p>
                        <p className="text-gray-500 text-xs">{e.start_date} – {e.end_date}</p>
                        {e.bullets?.slice(0, 2).map((b, j) => <p key={j} className="text-gray-400 mt-1">• {b}</p>)}
                      </div>
                    ))}
                  </div>
                </details>
              )}
            </div>
          )}
        </div>
      )}

      {/* ── Search Settings Tab ── */}
      {tab === 'search' && config && (
        <form onSubmit={handleSaveConfig} className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-5">
          <div className="grid grid-cols-2 gap-5">
            <div>
              <label className="block text-sm text-gray-400 mb-2">Job Titles (one per line)</label>
              <textarea
                value={(config.search?.job_titles || []).join('\n')}
                onChange={e => cfgSet('search.job_titles', e.target.value.split('\n').map(s => s.trim()).filter(Boolean))}
                rows={5}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm resize-none focus:outline-none focus:border-blue-500"
              />
            </div>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-gray-400 mb-2">Location</label>
                <input
                  value={config.search?.location || ''}
                  onChange={e => cfgSet('search.location', e.target.value)}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm focus:outline-none focus:border-blue-500"
                  placeholder="Remote"
                />
              </div>
              <div>
                <label className="block text-sm text-gray-400 mb-2">Minimum Salary ($)</label>
                <input
                  type="number"
                  value={config.search?.salary_min || 0}
                  onChange={e => cfgSet('search.salary_min', parseInt(e.target.value))}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-5">
            <div>
              <label className="block text-sm text-gray-400 mb-2">Job Boards</label>
              <div className="space-y-2">
                {['indeed', 'ziprecruiter'].map(src => (
                  <label key={src} className="flex items-center gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={(config.search?.sources || []).includes(src)}
                      onChange={e => {
                        const current = config.search?.sources || []
                        cfgSet('search.sources', e.target.checked ? [...current, src] : current.filter(s => s !== src))
                      }}
                      className="w-4 h-4 accent-blue-500"
                    />
                    <span className="text-sm capitalize">{src}</span>
                  </label>
                ))}
              </div>
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-2">
                AI Match Threshold: <span className="text-white font-medium">{Math.round((config.ai?.qualification_threshold || 0.7) * 100)}%</span>
              </label>
              <input
                type="range" min="0" max="1" step="0.05"
                value={config.ai?.qualification_threshold || 0.7}
                onChange={e => cfgSet('ai.qualification_threshold', parseFloat(e.target.value))}
                className="w-full accent-blue-500"
              />
              <p className="text-xs text-gray-500 mt-1">Jobs scoring above this are marked Qualified</p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-5">
            <div>
              <label className="block text-sm text-gray-400 mb-2">Cover Letter Tone</label>
              <select
                value={config.ai?.cover_letter_tone || 'professional'}
                onChange={e => cfgSet('ai.cover_letter_tone', e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm focus:outline-none focus:border-blue-500"
              >
                <option>professional</option>
                <option>conversational</option>
                <option>enthusiastic</option>
              </select>
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-2">Max Jobs Per Run</label>
              <input
                type="number" min="5" max="100"
                value={config.search?.max_jobs_per_run || 30}
                onChange={e => cfgSet('search.max_jobs_per_run', parseInt(e.target.value))}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="flex items-center gap-3">
            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={config.search?.require_quick_apply ?? true}
                onChange={e => cfgSet('search.require_quick_apply', e.target.checked)}
                className="w-4 h-4 accent-blue-500"
              />
              <span className="text-sm">Only Easy Apply / 1-Click Apply jobs</span>
            </label>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={config.application?.auto_apply ?? false}
                onChange={e => cfgSet('application.auto_apply', e.target.checked)}
                className="w-4 h-4 accent-blue-500"
              />
              <span className="text-sm">Auto-apply mode <span className="text-yellow-400">(skips review step)</span></span>
            </label>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="w-full bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 text-white font-medium py-3 rounded-xl"
          >
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
          {saveMsg && <p className="text-green-400 text-sm text-center">{saveMsg}</p>}
        </form>
      )}

      {/* ── Advanced Tab ── */}
      {tab === 'advanced' && config && (
        <form onSubmit={handleSaveConfig} className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-5">
          <div className="grid grid-cols-2 gap-5">
            <div>
              <label className="block text-sm text-gray-400 mb-2">Max Applications Per Day</label>
              <input
                type="number" min="1" max="100"
                value={config.rate_limiting?.max_applications_per_day || 20}
                onChange={e => cfgSet('rate_limiting.max_applications_per_day', parseInt(e.target.value))}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm focus:outline-none focus:border-blue-500"
              />
            </div>
            <div className="space-y-3">
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.application?.work_authorized ?? true}
                  onChange={e => cfgSet('application.work_authorized', e.target.checked)}
                  className="w-4 h-4 accent-blue-500"
                />
                <span className="text-sm">Authorized to work in the US</span>
              </label>
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.application?.require_sponsorship ?? false}
                  onChange={e => cfgSet('application.require_sponsorship', e.target.checked)}
                  className="w-4 h-4 accent-blue-500"
                />
                <span className="text-sm">Require visa sponsorship</span>
              </label>
            </div>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-2">Company Blacklist (one per line)</label>
            <textarea
              value={(config.blacklist?.companies || []).join('\n')}
              onChange={e => cfgSet('blacklist.companies', e.target.value.split('\n').map(s => s.trim()).filter(Boolean))}
              rows={5}
              placeholder="Companies to never apply to..."
              className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm resize-none focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-2">Required Keywords (one per line)</label>
            <textarea
              value={(config.filters?.required_keywords || []).join('\n')}
              onChange={e => cfgSet('filters.required_keywords', e.target.value.split('\n').map(s => s.trim()).filter(Boolean))}
              rows={4}
              placeholder="Job description must include these words..."
              className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm resize-none focus:outline-none focus:border-blue-500"
            />
          </div>

          <button type="submit" disabled={saving} className="w-full bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 text-white font-medium py-3 rounded-xl">
            {saving ? 'Saving...' : 'Save Advanced Settings'}
          </button>
          {saveMsg && <p className="text-green-400 text-sm text-center">{saveMsg}</p>}
        </form>
      )}
    </div>
  )
}
