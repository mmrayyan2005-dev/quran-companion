import { createContext, useContext, useState, useCallback } from 'react';
import { api } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('access_token'));

  const login = useCallback(async (email, password) => {
    const data = await api.login(email, password);
    localStorage.setItem('access_token', data.access_token);
    setToken(data.access_token);
  }, []);

  // Signing up no longer logs you in: the account only works after you click the
  // link in the confirmation email. Resolves to the server's "check your inbox" message.
  const signup = useCallback(async (email, password) => {
    const data = await api.signup(email, password);
    return data.message;
  }, []);

  // Called by the confirmation page: the email link proves the address, so it logs you in.
  const confirmEmail = useCallback(async (emailToken) => {
    const data = await api.verifyEmail(emailToken);
    localStorage.setItem('access_token', data.access_token);
    setToken(data.access_token);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('access_token');
    setToken(null);
  }, []);

  const value = { token, isAuthenticated: Boolean(token), login, signup, confirmEmail, logout };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
