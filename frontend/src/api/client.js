async function request(url, options = {}) {
  const resp = await fetch(url, {
    credentials: 'same-origin',
    ...options,
  })
  if (!resp.ok) {
    let msg = `请求失败 (${resp.status})`
    try {
      const data = await resp.json()
      if (data?.detail) msg = data.detail
    } catch {
      // ignore non-json error bodies
    }
    const err = new Error(msg)
    err.status = resp.status
    throw err
  }
  return resp.json()
}

export const api = {
  getConfig: () => request('/api/config'),
  login: (password) =>
    request('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  createSession: () => request('/api/sessions', { method: 'POST' }),
  deleteSession: (sid) => request(`/api/sessions/${sid}`, { method: 'DELETE' }),

  uploadPhotos: (sid, files) => {
    const fd = new FormData()
    for (const f of files) fd.append('files', f)
    return request(`/api/sessions/${sid}/photos`, { method: 'POST', body: fd })
  },

  deletePhoto: (sid, photoId) =>
    request(`/api/sessions/${sid}/photos/${photoId}`, { method: 'DELETE' }),

  getPrompt: (sid, target = 'gemini') =>
    request(`/api/sessions/${sid}/prompt?target=${encodeURIComponent(target)}`),

  importAiJson: (sid, rawText, coordFormat = 'auto', cropMode = 'auto_aspect') =>
    request(`/api/sessions/${sid}/import-ai-json`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ raw_text: rawText, coord_format: coordFormat, crop_mode: cropMode }),
    }),

  recognizePhoto: (sid, photoId, { cropMode = 'auto_aspect' } = {}) =>
    request(`/api/sessions/${sid}/photos/${photoId}/recognize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ crop_mode: cropMode }),
    }),

  cropPhoto: (sid, payload) =>
    request(`/api/sessions/${sid}/crop`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listTemplates: () => request('/api/templates'),

  saveDefaultTemplate: ({ sessionId, templateId, uploadedTemplateId, filename }) =>
    request('/api/templates/save-default', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: sessionId,
        template_id: templateId || null,
        uploaded_template_id: uploadedTemplateId || null,
        filename: filename || null,
      }),
    }),

  inspectTemplate: ({ sessionId, templateId, sheetName, file }) => {
    const fd = new FormData()
    fd.append('session_id', sessionId)
    if (templateId) fd.append('template_id', templateId)
    if (sheetName) fd.append('sheet_name', sheetName)
    if (file) fd.append('file', file)
    return request('/api/templates/inspect', { method: 'POST', body: fd })
  },

  async exportExcel(payload) {
    const resp = await fetch('/api/export/excel', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!resp.ok) {
      let msg = `导出失败 (${resp.status})`
      try {
        const data = await resp.json()
        if (data?.detail) msg = data.detail
      } catch {
        // ignore
      }
      throw new Error(msg)
    }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const name = payload.filename?.trim() || '订货单.xlsx'
    a.download = name.toLowerCase().endsWith('.xlsx') ? name : `${name}.xlsx`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },
}
