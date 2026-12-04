export interface Device {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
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

export async function fetchDevices(signal: AbortSignal): Promise<Device[]> {
  const response = await fetch('/devices', {
    signal,
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new Error(`The devices request returned HTTP ${response.status}.`)
  }

  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error('The devices API returned an unexpected response.')
  }

  return data
}
