import { useState, type FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'

export function LoginPage() {
  const { login } = useAuth()
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    const form = event.currentTarget
    const fields = new FormData(form)
    const username = fields.get('username')
    const password = fields.get('password')
    if (typeof username !== 'string' || typeof password !== 'string') return
    setLoading(true)
    setError('')
    try {
      await login(username, password)
      form.reset()
    } catch {
      setError('Unable to sign in. Check your credentials and connection, then try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <p className="login-brand">NetPulse</p>
        <p className="eyebrow">NETWORK OPERATIONS</p>
        <h1 id="login-title">Welcome back</h1>
        <p className="intro">Sign in to access your network dashboard.</p>
        <form className="login-form" onSubmit={submit} aria-busy={loading}>
          {error && <p className="form-error" role="alert">{error}</p>}
          <label>Username<input name="username" autoComplete="username" required maxLength={150} /></label>
          <label>Password<input name="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required maxLength={1024} /></label>
          <button type="button" className="show-password" onClick={() => setShowPassword(!showPassword)}>
            {showPassword ? 'Hide password' : 'Show password'}
          </button>
          <button type="submit" className="primary-button" disabled={loading}>{loading ? 'Signing in...' : 'Sign in'}</button>
        </form>
      </section>
    </main>
  )
}
