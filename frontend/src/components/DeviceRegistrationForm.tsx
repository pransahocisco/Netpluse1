import { useEffect, useRef, useState, type FormEvent } from 'react'
import { deviceTypes, registerDevice, type Device } from '../api/devices'

const ipv4Octet = '(?:0|[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])'
const ipv4Pattern = `${ipv4Octet}(?:\\.${ipv4Octet}){3}`

interface DeviceRegistrationFormProps {
  onCancel: () => void
  onRegistered: (device: Device) => void
}

export function DeviceRegistrationForm({ onCancel, onRegistered }: DeviceRegistrationFormProps) {
  const nameInput = useRef<HTMLInputElement>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => {
    nameInput.current?.focus()
    return () => controller.current?.abort()
  }, [])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isSubmitting) return

    const fields = new FormData(event.currentTarget)
    const name = fields.get('name')
    const ipAddress = fields.get('ip_address')
    const deviceType = deviceTypes.find((type) => type === fields.get('device_type'))
    if (typeof name !== 'string' || !name.trim() || typeof ipAddress !== 'string' || !deviceType) {
      setError('Complete all required registration fields.')
      return
    }

    setError(null)
    setIsSubmitting(true)
    controller.current = new AbortController()
    let device: Device
    try {
      device = await registerDevice({ name, device_type: deviceType, ip_address: ipAddress }, controller.current.signal)
    } catch (failure: unknown) {
      if (controller.current.signal.aborted) return
      setError(failure instanceof Error ? failure.message : 'Registration failed. Please try again.')
      setIsSubmitting(false)
      return
    }
    if (!controller.current.signal.aborted) onRegistered(device)
  }

  return (
    <section className="registration-panel" aria-labelledby="registration-title">
      <h3 id="registration-title">Add a device</h3>
      <p id="registration-help">All fields are required. New devices start online.</p>
      <form onSubmit={handleSubmit} aria-describedby="registration-help" aria-busy={isSubmitting}>
        {error && <p className="form-error" role="alert">{error}</p>}
        <fieldset disabled={isSubmitting}>
          <legend className="visually-hidden">Device registration details</legend>
          <div className="registration-fields">
            <label>
              Device name
              <input ref={nameInput} name="name" required pattern={String.raw`.*\S.*`}
                title="Enter a name containing at least one non-whitespace character." />
            </label>
            <label>
              Device type
              <select name="device_type" required defaultValue="">
                <option value="" disabled>Select a type</option>
                {deviceTypes.map((type) => <option key={type} value={type}>{type[0].toUpperCase() + type.slice(1)}</option>)}
              </select>
            </label>
            <label>
              IP address
              <input name="ip_address" required pattern={ipv4Pattern} inputMode="decimal"
                placeholder="192.0.2.10" aria-describedby="ip-help"
                title="Enter a valid IPv4 address with four numbers from 0 to 255, without leading zeros." />
              <span id="ip-help" className="field-help">IPv4 only, for example 192.0.2.10.</span>
            </label>
          </div>
          <div className="form-actions">
            <button type="submit" className="primary-button">{isSubmitting ? 'Registering...' : 'Register device'}</button>
            <button type="button" className="secondary-button" onClick={onCancel}>Cancel</button>
          </div>
        </fieldset>
        <span className="visually-hidden" role="status">{isSubmitting ? 'Registering device. Please wait.' : ''}</span>
      </form>
    </section>
  )
}
