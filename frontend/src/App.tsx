import { useEffect, useRef, useState } from 'react'
import { deviceStatuses, deviceTypes, fetchDevices, updateDeviceStatus, type Device, type DeviceFilters } from './api/devices'
import { useAuth, type User } from './auth/AuthContext'
import { DeviceRegistrationForm } from './components/DeviceRegistrationForm'
import { DeviceAnalyticsPanel } from './components/DeviceAnalyticsPanel'
import { LoginPage } from './components/LoginPage'
import './App.css'

type DeviceState =
  | { status: 'loading' }
  | { status: 'ready'; devices: Device[] }
  | { status: 'error'; message: string }

function App() {
  const { user, logout } = useAuth()
  return user ? <Dashboard user={user} logout={logout} /> : <LoginPage />
}

function Dashboard({ user, logout }: { user: User; logout: () => void }) {
  const [state, setState] = useState<DeviceState>({ status: 'loading' })
  const [filteredState, setFilteredState] = useState<DeviceState>({ status: 'loading' })
  const [filters, setFilters] = useState<DeviceFilters>({})
  const [attempt, setAttempt] = useState(0)
  const [showRegistration, setShowRegistration] = useState(false)
  const [successMessage, setSuccessMessage] = useState('')
  const [statusError, setStatusError] = useState('')
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const statusRequest = useRef<AbortController | null>(null)
  const addButton = useRef<HTMLButtonElement>(null)
  const registrationWasOpen = useRef(false)
  const hasFilters = Boolean(filters.search || filters.status || filters.device_type)

  useEffect(() => () => statusRequest.current?.abort(), [])

  async function changeStatus(device: Device) {
    if (updatingId) return
    const controller = new AbortController()
    statusRequest.current = controller
    setUpdatingId(device.device_id)
    setStatusError('')
    try {
      await updateDeviceStatus(device, controller.signal)
      if (!controller.signal.aborted) reloadDevices()
    } catch (error: unknown) {
      if (!controller.signal.aborted) setStatusError(error instanceof Error ? error.message : 'Status update failed.')
    } finally {
      if (!controller.signal.aborted) setUpdatingId(null)
    }
  }

  useEffect(() => {
    if (registrationWasOpen.current && !showRegistration) {
      addButton.current?.focus()
    }
    registrationWasOpen.current = showRegistration
  }, [showRegistration])

  function closeRegistration() {
    setShowRegistration(false)
  }

  function handleRegistered(device: Device) {
    closeRegistration()
    setSuccessMessage(`Device "${device.name}" registered successfully.`)
    reloadDevices()
  }

  function reloadDevices() {
    setState({ status: 'loading' })
    setFilteredState({ status: 'loading' })
    setAttempt((previous) => previous + 1)
  }

  function updateFilters(next: DeviceFilters) {
    setFilteredState({ status: 'loading' })
    setFilters(next)
  }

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

  useEffect(() => {
    const controller = new AbortController()

    async function loadFilteredDevices() {
      try {
        const devices = await fetchDevices(controller.signal, filters)
        if (!controller.signal.aborted) {
          setFilteredState({ status: 'ready', devices })
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setFilteredState({
            status: 'error',
            message: error instanceof Error ? error.message : 'The request failed.',
          })
        }
      }
    }

    void loadFilteredDevices()
    return () => controller.abort()
  }, [filters, attempt])

  const inventoryState = filteredState
  const devices = inventoryState.status === 'ready' ? inventoryState.devices : null
  const allDevices = state.status === 'ready' ? state.devices : null
  const cards = [
    { label: 'Total Devices', value: allDevices?.length, tone: 'total', detail: 'In your inventory' },
    {
      label: 'Online Devices',
      value: allDevices?.filter((device) => device.status === 'online').length,
      tone: 'online',
      detail: 'Currently online',
    },
    {
      label: 'Offline Devices',
      value: allDevices?.filter((device) => device.status === 'offline').length,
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
          <div className="account-controls">
            <span>{user.username} <span className="role-label">{user.role}</span></span>
            <button type="button" className="logout-button" onClick={logout}>Log out</button>
          </div>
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

        {state.status === 'error' && (
          <div className="summary-error form-error" role="alert">
            <p>Unable to load full inventory totals. {state.message}</p>
            <button type="button" className="secondary-button" onClick={reloadDevices}>Retry totals</button>
          </div>
        )}

        <DeviceAnalyticsPanel key={attempt} />

        <section className="inventory" aria-labelledby="inventory-title" aria-busy={inventoryState.status === 'loading'}>
          <div className="inventory-heading">
            <div>
              <h2 id="inventory-title">Device inventory</h2>
              <p>All registered devices and their current status.</p>
            </div>
            <div className="inventory-actions">
              {devices !== null && (
                <span className="record-count" role="status">
                  {devices.length} {hasFilters ? 'matching ' : ''}{devices.length === 1 ? 'device' : 'devices'}
                </span>
              )}
              {user.role === 'admin' && <button ref={addButton} type="button" className="primary-button"
                aria-expanded={showRegistration} aria-controls="device-registration"
                disabled={showRegistration} onClick={() => {
                  setSuccessMessage('')
                  setShowRegistration(true)
                }}>
                Add Device
              </button>}
            </div>
          </div>

          <div role="status" className={successMessage ? 'registration-success' : 'visually-hidden'}>
            {successMessage}
          </div>
          <div id="device-registration">
            {user.role === 'admin' && showRegistration && (
              <DeviceRegistrationForm onCancel={closeRegistration} onRegistered={handleRegistered} />
            )}
          </div>
          {statusError && <p className="form-error" role="alert">{statusError}</p>}

          <div className="inventory-filters" role="search" aria-label="Device inventory filters">
            <label>
              Search devices
              <input type="search" placeholder="Search by name or IP" value={filters.search ?? ''}
                onChange={(event) => updateFilters({ ...filters, search: event.currentTarget.value })} />
            </label>
            <label>
              Filter by status
              <select value={filters.status ?? ''} onChange={(event) => {
                const status = deviceStatuses.find((value) => value === event.currentTarget.value)
                updateFilters({ ...filters, status })
              }}>
                <option value="">All</option>
                {deviceStatuses.map((status) => (
                  <option key={status} value={status}>{status[0].toUpperCase() + status.slice(1)}</option>
                ))}
              </select>
            </label>
            <label>
              Filter by device type
              <select value={filters.device_type ?? ''} onChange={(event) => {
                const device_type = deviceTypes.find((value) => value === event.currentTarget.value)
                updateFilters({ ...filters, device_type })
              }}>
                <option value="">All</option>
                {deviceTypes.map((type) => (
                  <option key={type} value={type}>{type[0].toUpperCase() + type.slice(1)}</option>
                ))}
              </select>
            </label>
            <button type="button" className="secondary-button" disabled={!hasFilters}
              onClick={() => updateFilters({})}>
              Clear Filters
            </button>
          </div>

          {inventoryState.status === 'loading' && (
            <div className="inventory-state" role="status">
              <span className="loading-mark" aria-hidden="true" />
              <h3>Loading devices</h3>
              <p>Fetching the latest inventory from NetPulse.</p>
            </div>
          )}

          {inventoryState.status === 'error' && (
            <div className="inventory-state error-state" role="alert">
              <h3>Unable to load devices</h3>
              <p>{inventoryState.message} Check that FastAPI is running at http://127.0.0.1:8001.</p>
              <button type="button" onClick={reloadDevices}>
                Try again
              </button>
            </div>
          )}

          {devices?.length === 0 && (
            <div className="inventory-state" role="status">
              <h3>{hasFilters ? 'No matching devices' : 'No devices yet'}</h3>
              <p>{hasFilters
                ? 'Try a different search or clear the filters.'
                : user.role === 'admin' ? 'Select Add Device to register your first network device.' : 'No devices have been registered.'}</p>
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
                    {user.role === 'admin' && <th scope="col">Action</th>}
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
                      {user.role === 'admin' && <td>
                        <button type="button" className="secondary-button status-action"
                          disabled={updatingId !== null} onClick={() => void changeStatus(device)}>
                          {updatingId === device.device_id ? 'Updating...' : `Set ${device.status === 'online' ? 'offline' : 'online'}`}
                        </button>
                      </td>}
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
