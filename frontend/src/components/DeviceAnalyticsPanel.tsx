import { useEffect, useState } from 'react'
import { fetchDeviceAnalytics, type DeviceAnalytics } from '../api/analytics'
import './DeviceAnalyticsPanel.css'

type AnalyticsState =
  | { status: 'loading' }
  | { status: 'ready'; data: DeviceAnalytics }
  | { status: 'error'; message: string }

export function DeviceAnalyticsPanel() {
  const [state, setState] = useState<AnalyticsState>({ status: 'loading' })
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const data = await fetchDeviceAnalytics(controller.signal)
        if (!controller.signal.aborted) setState({ status: 'ready', data })
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setState({ status: 'error', message: error instanceof Error ? error.message : 'Analytics request failed.' })
        }
      }
    }
    void load()
    return () => controller.abort()
  }, [retry])

  return (
    <section className="analytics" aria-labelledby="analytics-title" aria-busy={state.status === 'loading'}>
      <h2 id="analytics-title">Network health insights</h2>
      <p className="analytics-intro">Full-inventory analytics from SQLite, independent of table filters.</p>
      {state.status === 'loading' && <p role="status">Loading analytics...</p>}
      {state.status === 'error' && (
        <div className="form-error" role="alert">
          <p>{state.message}</p>
          <button type="button" className="secondary-button" onClick={() => {
            setState({ status: 'loading' })
            setRetry((value) => value + 1)
          }}>
            Retry analytics
          </button>
        </div>
      )}
      {state.status === 'ready' && (
        <>
          <div className="analytics-overview">
            <section className="analytics-panel" aria-labelledby="distribution-title">
              <h3 id="distribution-title">Device Analytics</h3>
              <p className="analytics-legend"><span className="legend-online" />Online <span className="legend-offline" />Offline</p>
              {state.data.devices_by_type.length === 0 && <p>No devices to analyze.</p>}
              {state.data.devices_by_type.map((group) => (
                <div className="distribution-row" key={group.device_type}>
                  <div className="distribution-label">
                    <strong className="device-type">{group.device_type}</strong>
                    <span>{group.online_count} online / {group.offline_count} offline</span>
                  </div>
                  <div className="distribution-bar" role="img"
                    aria-label={`${group.device_type}: ${group.online_count} online, ${group.offline_count} offline, ${group.total_devices} total`}>
                    <span className="bar-online" style={{ width: `${group.total_devices ? group.online_count / group.total_devices * 100 : 0}%` }} />
                    <span className="bar-offline" style={{ width: `${group.total_devices ? group.offline_count / group.total_devices * 100 : 0}%` }} />
                  </div>
                </div>
              ))}
            </section>
            <section className="analytics-panel" aria-labelledby="alerts-title">
              <h3 id="alerts-title">Alert Analytics</h3>
              <dl className="alert-totals">
                <div><dt>Total alerts</dt><dd data-testid="total-alerts">{state.data.total_alerts}</dd></div>
                <div><dt>Repeated-alert devices</dt><dd data-testid="repeated-devices">{state.data.repeated_alert_device_count}</dd></div>
              </dl>
              <h4>Devices with more than one alert</h4>
              {state.data.repeated_alert_devices.length === 0
                ? <p>No devices have repeated alerts.</p>
                : (
                  <div className="table-scroll" role="region" aria-label="Repeated-alert devices" tabIndex={0}>
                    <table>
                      <caption className="visually-hidden">Devices with more than one persisted alert</caption>
                      <thead><tr><th scope="col">Device</th><th scope="col">Alerts</th></tr></thead>
                      <tbody>{state.data.repeated_alert_devices.map((device) => (
                        <tr key={device.device_id}>
                          <th scope="row">{device.device_name}<span className="analytics-id">{device.device_id}</span></th>
                          <td>{device.alert_count}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                )}
            </section>
          </div>
          <section className="analytics-panel latest-alerts" aria-labelledby="latest-title">
            <h3 id="latest-title">Latest alert per device</h3>
            {state.data.latest_alerts.length === 0
              ? <p>No alerts linked to existing devices.</p>
              : <div className="latest-grid">{state.data.latest_alerts.map((alert) => (
                <article className="latest-alert" key={alert.alert_id}>
                  <h4>{alert.device_name}</h4>
                  <time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time>
                  <p>{alert.message}</p>
                  <span className="analytics-id">Alert #{alert.alert_id}</span>
                </article>
              ))}</div>}
          </section>
        </>
      )}
    </section>
  )
}
