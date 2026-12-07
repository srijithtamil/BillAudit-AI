async function request(path, options = {}) {
  const res = await fetch(path, options)
  const contentType = res.headers.get('content-type') || ''
  const data = contentType.includes('application/json') ? await res.json() : await res.text()
  if (!res.ok) {
    const msg = typeof data === 'object' && data?.detail ? data.detail : `HTTP ${res.status}`
    throw new Error(msg)
  }
  return data
}

export const api = {
  health: () => request('/api/health'),
  listSamples: () => request('/api/samples'),
  getSample: (claimId) => request(`/api/samples/${encodeURIComponent(claimId)}`),
  extract: (payload) =>
    request('/api/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  audit: (payload) =>
    request('/api/audit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  letter: (payload) =>
    request('/api/letter', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  benchmark: (useCache) =>
    request('/api/benchmark', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ use_cache: useCache }),
    }),
  uploadFile: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('/api/upload', { method: 'POST', body: fd })
  },
}
