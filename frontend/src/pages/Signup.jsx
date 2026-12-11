import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../api/client';

export default function Signup() {
  const { signup } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [sentMessage, setSentMessage] = useState(null); // set once the email has been sent
  const [resendNote, setResendNote] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      setSentMessage(await signup(email, password));
    } catch (err) {
      setError(err.message);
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

  if (sentMessage) {
    return (
      <div className="page">
        <p className="eyebrow">One more step</p>
        <h1>Check your email</h1>
        <div className="divider"><span className="divider-mark" /></div>
        <div className="card" style={{ cursor: 'default' }}>
          <p style={{ marginBottom: '0.75rem' }}>{sentMessage}</p>
          <p className="muted" style={{ marginBottom: 0 }}>
            Your account is created as soon as you open the link. Wrong address? Go back and sign up
            again with the right one.
          </p>
        </div>
        <button className="btn-secondary btn" type="button" onClick={handleResend}>
          Resend the email
        </button>
        {resendNote && <p className="muted" style={{ marginTop: '0.75rem' }}>{resendNote}</p>}
        <p className="muted" style={{ marginTop: '1.5rem' }}>
          Already confirmed? <Link to="/login">Log in</Link>
        </p>
      </div>
    );
  }

  return (
    <div className="page">
      <p className="eyebrow">Get started</p>
      <h1>Create your account</h1>
      <div className="divider"><span className="divider-mark" /></div>

      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <span className="muted">We'll send a confirmation link to this address.</span>
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={8}
            required
          />
          <span className="muted">At least 8 characters.</span>
        </div>
        {error && <p className="error-text">{error}</p>}
        <button className="btn" type="submit" disabled={loading}>
          {loading ? 'Sending confirmation email…' : 'Sign up'}
        </button>
      </form>

      <p className="muted" style={{ marginTop: '1.5rem' }}>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </div>
  );
}
