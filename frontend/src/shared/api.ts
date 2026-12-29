export async function request<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch('/api/debates' + path, { signal })
  if (!response.ok) throw new Error('Cannot load session data')
  return response.json()
}

export async function launch(body: object, resume?: string): Promise<{ debate_id: string }> {
  const url = '/api/debates' + (resume ? '/' + encodeURIComponent(resume) + '/resume' : '')
  const response = await fetch(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    const message = Array.isArray(detail) ? detail[0]?.msg : detail
    throw new Error(typeof message === 'string' ? message : 'Could not start the debate. Refresh sessions to check its status.')
  }
  return response.json()
}
