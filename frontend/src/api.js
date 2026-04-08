const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function req(method, path, body, isForm = false) {
  const opts = { method, headers: {} }
  if (body && !isForm) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  } else if (isForm) {
    opts.body = body
  }
  const res = await fetch(BASE + path, opts)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Request failed')
  }
  return res.json()
}

export const api = {
  health:           ()           => req('GET',  '/api/health'),
  getResume:        ()           => req('GET',  '/api/resume'),
  uploadResume:     (form)       => req('POST', '/api/resume/upload', form, true),
  updateSkills:     (skills)     => req('PUT',  '/api/resume/skills', { skills }),
  getConfig:        ()           => req('GET',  '/api/config'),
  saveConfig:       (config)     => req('PUT',  '/api/config', { config }),
  getStats:         ()           => req('GET',  '/api/stats'),
  startSearch:      ()           => req('POST', '/api/search'),
  searchStatus:     ()           => req('GET',  '/api/search/status'),
  startQualify:     ()           => req('POST', '/api/qualify'),
  qualifyStatus:    ()           => req('GET',  '/api/qualify/status'),
  getApplications:  (status)     => req('GET',  `/api/applications${status ? `?status=${status}` : ''}`),
  setStatus:        (id, status) => req('PUT',  `/api/applications/${id}/status`, { status }),
  saveCoverLetter:  (id, text)   => req('PUT',  `/api/applications/${id}/cover_letter`, { text }),
  applyOne:         (id)         => req('POST', `/api/apply/${id}`),
  applyBulk:        ()           => req('POST', '/api/apply/bulk'),
  applyStatus:      ()           => req('GET',  '/api/apply/status'),
}
