import { deviceTypes, type Device } from './devices'
import { apiError, apiRequest } from './client'

interface DeviceTypeAnalytics {
  device_type: Device['device_type']
  total_devices: number
  online_count: number
  offline_count: number
}

interface DeviceAlertCount {
  device_id: string
  device_name: string
  alert_count: number
}

interface LatestDeviceAlert {
  alert_id: number
  device_id: string
  device_name: string
  message: string
  timestamp: string
}

export interface DeviceAnalytics {
  total_devices: number
  online_count: number
  offline_count: number
  devices_by_type: DeviceTypeAnalytics[]
  total_alerts: number
  alerts_per_device: DeviceAlertCount[]
  repeated_alert_device_count: number
  repeated_alert_devices: DeviceAlertCount[]
  latest_alerts: LatestDeviceAlert[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isDeviceAlertCount(value: unknown): value is DeviceAlertCount {
  return isRecord(value) && typeof value.device_id === 'string'
    && typeof value.device_name === 'string' && isCount(value.alert_count)
}

function isDeviceTypeAnalytics(value: unknown): value is DeviceTypeAnalytics {
  return isRecord(value) && deviceTypes.some((type) => type === value.device_type)
    && isCount(value.total_devices) && isCount(value.online_count) && isCount(value.offline_count)
}

function isLatestAlert(value: unknown): value is LatestDeviceAlert {
  return isRecord(value) && isCount(value.alert_id) && typeof value.device_id === 'string'
    && typeof value.device_name === 'string' && typeof value.message === 'string'
    && typeof value.timestamp === 'string' && Number.isFinite(Date.parse(value.timestamp))
}

function isDeviceAnalytics(value: unknown): value is DeviceAnalytics {
  return isRecord(value)
    && isCount(value.total_devices) && isCount(value.online_count) && isCount(value.offline_count)
    && isCount(value.total_alerts) && isCount(value.repeated_alert_device_count)
    && Array.isArray(value.devices_by_type) && value.devices_by_type.every(isDeviceTypeAnalytics)
    && Array.isArray(value.alerts_per_device) && value.alerts_per_device.every(isDeviceAlertCount)
    && Array.isArray(value.repeated_alert_devices) && value.repeated_alert_devices.every(isDeviceAlertCount)
    && Array.isArray(value.latest_alerts) && value.latest_alerts.every(isLatestAlert)
}

export async function fetchDeviceAnalytics(signal: AbortSignal): Promise<DeviceAnalytics> {
  const response = await apiRequest('/analytics/devices', { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) {
    throw new Error(apiError(response.status))
  }
  const data: unknown = await response.json()
  if (!isDeviceAnalytics(data)) {
    throw new Error('The analytics API returned an unexpected response.')
  }
  return data
}
