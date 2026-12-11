import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

// Opened from the link in the confirmation email: /verify?token=...
export default function VerifyEmail() {
  const { confirmEmail } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token');
  const [status, setStatus] = useState(token ? 'working' : 'error');
  const [error, setError] = useState(token ? null : 'This confirmation link is incomplete.');
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    confirmEmail(token)
      .then(() => {
        setStatus('done');
        setTimeout(() => navigate('/', { replace: true }), 1800);
      })
      .catch((err) => {
        setError(err.message);
        setStatus('error');
      });
  }, [token, confirmEmail, navigate]);

  return (
    <div className="page">
      <p className="eyebrow">Email confirmation</p>
      <h1>
        {status === 'working' && 'Confirming…'}
        {status === 'done' && 'Email confirmed'}
        {status === 'error' && "Couldn't confirm"}
      </h1>
      <div className="divider"><span className="divider-mark" /></div>

      {status === 'working' && <p className="muted">Just a moment.</p>}
      {status === 'done' && (
        <p>Your account is active and you're logged in. Taking you to the app…</p>
      )}
      {status === 'error' && (
        <>
          <p className="error-text" style={{ margin: '0 0 1rem 0' }}>{error}</p>
          <Link to="/login">Go to log in</Link>
          <span className="muted"> to request a new link.</span>
        </>
      )}
    </div>
  );
}
