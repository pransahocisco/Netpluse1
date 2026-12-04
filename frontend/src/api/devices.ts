import { apiError, apiRequest } from './client'

export const deviceTypes = ['router', 'switch', 'server'] as const
export const deviceStatuses = ['online', 'offline'] as const

export interface Device {
  device_id: string
  name: string
  device_type: (typeof deviceTypes)[number]
  ip_address: string
  status: 'online' | 'offline'
}

export type DeviceRegistration = Pick<Device, 'name' | 'device_type' | 'ip_address'> & {
  status?: Device['status']
}

export interface DeviceFilters {
  search?: string
  status?: Device['status']
  device_type?: Device['device_type']
}

function isDevice(value: unknown): value is Device {
  return (
    typeof value === 'object' &&
    value !== null &&
    'device_id' in value && typeof value.device_id === 'string' &&
    'name' in value && typeof value.name === 'string' &&
    'device_type' in value &&
    (value.device_type === 'router' || value.device_type === 'switch' || value.device_type === 'server') &&
    'ip_address' in value && typeof value.ip_address === 'string' &&
    'status' in value && (value.status === 'online' || value.status === 'offline')
  )
}

export async function fetchDevices(signal: AbortSignal, filters: DeviceFilters = {}): Promise<Device[]> {
  const params = new URLSearchParams()
  if (filters.search) params.set('search', filters.search)
  if (filters.status) params.set('status', filters.status)
  if (filters.device_type) params.set('device_type', filters.device_type)
  const query = params.toString()
  const response = await apiRequest(query ? `/devices?${query}` : '/devices', {
    signal,
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new Error(apiError(response.status))
  }

  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error('The devices API returned an unexpected response.')
  }

  return data
}

function registrationError(data: unknown): string | undefined {
  if (typeof data !== 'object' || data === null || !('detail' in data)) {
    return undefined
  }
  if (typeof data.detail === 'string') {
    return data.detail
  }
  if (Array.isArray(data.detail)) {
    const messages = data.detail.flatMap((item: unknown) => {
      if (typeof item !== 'object' || item === null || !('msg' in item) || typeof item.msg !== 'string') {
        return []
      }
      const field = 'loc' in item && Array.isArray(item.loc)
        ? item.loc.slice(1).filter((part: unknown) => typeof part === 'string').join('.')
        : ''
      return [field ? `${field}: ${item.msg}` : item.msg]
    })
    return messages.length > 0 ? messages.join(' ') : undefined
  }
  return undefined
}

export async function registerDevice(payload: DeviceRegistration, signal?: AbortSignal): Promise<Device> {
  let response: Response
  try {
    response = await apiRequest('/devices', {
      method: 'POST',
      signal,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  } catch {
    throw new Error('Could not confirm registration. Check your connection and inventory before retrying.')
  }

  if (!response.ok) {
    if (response.status === 401 || response.status === 403) throw new Error(apiError(response.status))
    const fallback = response.status === 409
      ? 'This device already exists.'
      : response.status === 422
        ? 'Check the registration fields and try again.'
        : `Registration failed (HTTP ${response.status}).`
    if (!response.headers.get('Content-Type')?.includes('application/json')) {
      throw new Error(fallback)
    }
    let data: unknown
    try {
      data = await response.json()
    } catch {
      throw new Error(`${fallback} The server returned an unreadable error response.`)
    }
    throw new Error(registrationError(data) || fallback)
  }

  const unexpectedResponse = 'Registration was accepted, but the response could not be read. Refresh inventory before trying again.'
  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error(unexpectedResponse)
  }
  if (!isDevice(data)) {
    throw new Error(unexpectedResponse)
  }
  return data
}

export async function updateDeviceStatus(device: Device, signal: AbortSignal): Promise<void> {
  const response = await apiRequest(`/devices/${encodeURIComponent(device.device_id)}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status: device.status === 'online' ? 'offline' : 'online' }),
    signal,
  })
  if (!response.ok) throw new Error(apiError(response.status))
}
