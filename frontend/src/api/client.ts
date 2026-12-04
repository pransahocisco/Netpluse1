let currentToken: string | null = null
let onUnauthorized: (() => void) | null = null
let sessionGeneration = 0

export function setApiSession(token: string | null, unauthorized: (() => void) | null) {
  currentToken = token
  onUnauthorized = unauthorized
  sessionGeneration += 1
}

export async function apiRequest(
  path: string,
  init: RequestInit = {},
  options: { public?: boolean; token?: string } = {},
): Promise<Response> {
  if (!/^\/(?:auth|devices|analytics)(?:\/|\?|$)/.test(path)) {
    throw new Error('Invalid API path.')
  }
  const token = options.public ? null : options.token ?? currentToken
  const generation = sessionGeneration
  if (!options.public && !token) throw new Error('Sign in to continue.')
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(path, { ...init, headers })
  if (response.status === 401 && token && token === currentToken && generation === sessionGeneration) onUnauthorized?.()
  return response
}

export function apiError(status: number): string {
  if (status === 401) return 'Your session has expired. Please sign in again.'
  if (status === 403) return 'You do not have permission to perform this action.'
  if (status === 422) return 'Check the submitted fields and try again.'
  return `Request failed (HTTP ${status}).`
}
