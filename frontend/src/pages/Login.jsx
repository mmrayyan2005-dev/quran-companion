import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../api/client';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [needsConfirm, setNeedsConfirm] = useState(false); // 403: account exists but email not confirmed
  const [resendNote, setResendNote] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setNeedsConfirm(false);
    setResendNote(null);
    setLoading(true);
    try {
      await login(email, password);
      navigate('/');
    } catch (err) {
      setError(err.message);
      setNeedsConfirm(err.status === 403);
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    setResendNote(null);
    try {
      const data = await api.resendVerification(email);
      setResendNote(data.message);
    } catch (err) {
      setResendNote(err.message);
    }
  }

  return (
    <div className="page">
      <p className="eyebrow">Welcome back</p>
      <h1>Log in</h1>
      <div className="divider"><span className="divider-mark" /></div>

      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        {error && <p className="error-text">{error}</p>}
        {needsConfirm && (
          <div style={{ marginBottom: '1rem' }}>
            <button className="btn-secondary btn" type="button" onClick={handleResend}>
              Resend confirmation email
            </button>
            {resendNote && <p className="muted" style={{ marginTop: '0.6rem' }}>{resendNote}</p>}
          </div>
        )}
        <button className="btn" type="submit" disabled={loading}>
          {loading ? 'Logging in…' : 'Log in'}
        </button>
      </form>

      <p className="muted" style={{ marginTop: '1.5rem' }}>
        No account yet? <Link to="/signup">Sign up</Link>
      </p>
    </div>
  );
}
