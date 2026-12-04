import { useEffect, useState } from 'react'
import { fetchDevices, type Device } from './api/devices'
import './App.css'

type DeviceState =
  | { status: 'loading' }
  | { status: 'ready'; devices: Device[] }
  | { status: 'error'; message: string }

function App() {
  const [state, setState] = useState<DeviceState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const devices = await fetchDevices(controller.signal)
        if (!controller.signal.aborted) {
          setState({ status: 'ready', devices })
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setState({
            status: 'error',
            message: error instanceof Error ? error.message : 'The request failed.',
          })
        }
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [attempt])

  const devices = state.status === 'ready' ? state.devices : null
  const cards = [
    { label: 'Total Devices', value: devices?.length, tone: 'total', detail: 'In your inventory' },
    {
      label: 'Online Devices',
      value: devices?.filter((device) => device.status === 'online').length,
      tone: 'online',
      detail: 'Currently online',
    },
    {
      label: 'Offline Devices',
      value: devices?.filter((device) => device.status === 'offline').length,
      tone: 'offline',
      detail: 'Currently offline',
    },
  ]

  return (
    <>
      <a className="skip-link" href="#main">Skip to dashboard</a>
      <header className="topbar">
        <div className="topbar-content">
          <div className="brand">
            <svg className="brand-mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <path d="M3 17h6l4-10 6 19 4-9h6" />
            </svg>
            <span>NetPulse</span>
          </div>
          <span className="topbar-label">NETWORK OPERATIONS</span>
        </div>
      </header>

      <main id="main">
        <div className="page-heading">
          <p className="eyebrow">NETWORK OVERVIEW</p>
          <h1>NetPulse dashboard</h1>
          <p className="intro">Your device inventory, connected to the source.</p>
        </div>

        <section className="summary-grid" aria-label="Device summary">
          {cards.map((card) => (
            <article className={`summary-card ${card.tone}`} key={card.label}>
              <div className="card-heading">
                <h2>{card.label}</h2>
                <span className="card-indicator" aria-hidden="true" />
              </div>
              <p className="card-value">{card.value ?? '--'}</p>
              <p className="card-detail">
                {state.status === 'loading'
                  ? 'Waiting for device data'
                  : state.status === 'error'
                    ? 'Device data unavailable'
                    : card.detail}
              </p>
            </article>
          ))}
        </section>

        <section className="inventory" aria-labelledby="inventory-title" aria-busy={state.status === 'loading'}>
          <div className="inventory-heading">
            <div>
              <h2 id="inventory-title">Device inventory</h2>
              <p>All registered devices and their current status.</p>
            </div>
            {devices !== null && (
              <span className="record-count">{devices.length} {devices.length === 1 ? 'device' : 'devices'}</span>
            )}
          </div>

          {state.status === 'loading' && (
            <div className="inventory-state" role="status">
              <span className="loading-mark" aria-hidden="true" />
              <h3>Loading devices</h3>
              <p>Fetching the latest inventory from NetPulse.</p>
            </div>
          )}

          {state.status === 'error' && (
            <div className="inventory-state error-state" role="alert">
              <h3>Unable to load devices</h3>
              <p>{state.message} Check that FastAPI is running at http://127.0.0.1:8000.</p>
              <button type="button" onClick={() => {
                setState({ status: 'loading' })
                setAttempt((previous) => previous + 1)
              }}>
                Try again
              </button>
            </div>
          )}

          {devices?.length === 0 && (
            <div className="inventory-state" role="status">
              <h3>No devices yet</h3>
              <p>Devices registered with the API will appear here.</p>
            </div>
          )}

          {devices !== null && devices.length > 0 && (
            <div className="table-scroll" role="region" aria-label="Device inventory table" tabIndex={0}>
              <table>
                <caption className="visually-hidden">Registered devices with ID, name, type, IP address, and status</caption>
                <thead>
                  <tr>
                    <th scope="col">Device ID</th>
                    <th scope="col">Name</th>
                    <th scope="col">Type</th>
                    <th scope="col">IP address</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {devices.map((device) => (
                    <tr key={device.device_id}>
                      <td className="device-id">{device.device_id}</td>
                      <th scope="row" className="device-name">{device.name}</th>
                      <td><span className="device-type">{device.device_type}</span></td>
                      <td className="ip-address">{device.ip_address}</td>
                      <td>
                        <span className={`status-badge ${device.status}`}>
                          <span aria-hidden="true" />
                          {device.status === 'online' ? 'Online' : 'Offline'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <footer className="page-footer">NetPulse inventory is loaded from FastAPI and persisted in SQLite.</footer>
      </main>
    </>
  )
}

export default App
