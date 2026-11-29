'use client';

import { useState, FormEvent } from 'react';
import { useAuth } from './AuthContext';

export default function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setError('Please enter your username and password.');
      return;
    }
    setError('');
    setLoading(true);
    const result = await login(username.trim(), password);
    setLoading(false);
    if (result.error) {
      setError(result.error);
    }
  }

  return (
    <main
      style={{
        minHeight: '100dvh',
        background: 'var(--spruce-dark)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '24px',
      }}
    >
      <section
        aria-label="Sign in"
        style={{
          width: '100%',
          maxWidth: 420,
          background: 'var(--bg-card)',
          border: '1px solid var(--border)',
          borderRadius: 16,
          padding: '36px 32px',
          boxShadow: '0 24px 48px rgba(9, 26, 24, 0.35)',
        }}
      >
        <div style={{ textAlign: 'center', marginBottom: 28 }}>
          <div
            aria-hidden="true"
            style={{
              width: 48,
              height: 48,
              background: 'var(--spruce-dark)',
              color: 'var(--emerald-light)',
              borderRadius: 12,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              marginBottom: 14,
            }}
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="22 7 13.5 15.5 8.5 10.5 2 17" />
              <polyline points="16 7 22 7 22 13" />
            </svg>
          </div>
          <h1
            style={{
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: '-0.02em',
              color: 'var(--text-main)',
              marginBottom: 6,
            }}
          >
            Blitz Trader
          </h1>
          <p style={{ fontSize: 13.5, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
            Sign in with your IBKR credentials
          </p>
        </div>

        <form onSubmit={handleSubmit} noValidate>
          <div style={{ marginBottom: 16 }}>
            <label
              htmlFor="login-username"
              style={{
                display: 'block',
                fontSize: 12.5,
                fontWeight: 600,
                color: 'var(--text-main)',
                marginBottom: 6,
              }}
            >
              IBKR Username
            </label>
            <input
              id="login-username"
              type="text"
              autoComplete="username"
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter your IBKR username"
              style={{
                width: '100%',
                background: 'var(--bg-card-subtle)',
                border: `1px solid ${error ? 'var(--red-primary)' : 'var(--border-strong)'}`,
                borderRadius: 10,
                padding: '11px 13px',
                fontSize: 14,
                color: 'var(--text-main)',
                fontFamily: 'inherit',
              }}
            />
          </div>

          <div style={{ marginBottom: 22 }}>
            <label
              htmlFor="login-password"
              style={{
                display: 'block',
                fontSize: 12.5,
                fontWeight: 600,
                color: 'var(--text-main)',
                marginBottom: 6,
              }}
            >
              IBKR Password
            </label>
            <div style={{ position: 'relative' }}>
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your IBKR password"
                style={{
                  width: '100%',
                  background: 'var(--bg-card-subtle)',
                  border: `1px solid ${error ? 'var(--red-primary)' : 'var(--border-strong)'}`,
                  borderRadius: 10,
                  padding: '11px 42px 11px 13px',
                  fontSize: 14,
                  color: 'var(--text-main)',
                  fontFamily: 'inherit',
                }}
              />
              <button
                type="button"
                id="btn-toggle-password"
                onClick={() => setShowPassword((p) => !p)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                title={showPassword ? 'Hide password' : 'Show password'}
                style={{
                  position: 'absolute',
                  right: 10,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  color: 'var(--text-secondary)',
                  padding: 6,
                  display: 'flex',
                  alignItems: 'center',
                  borderRadius: 6,
                }}
              >
                {showPassword ? (
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                    <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                ) : (
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: 8,
                background: 'var(--red-badge-bg)',
                border: '1px solid var(--red-badge-border)',
                borderRadius: 10,
                padding: '10px 12px',
                marginBottom: 18,
              }}
            >
              <span style={{ fontSize: 13, color: 'var(--red-badge-text)', lineHeight: 1.5 }}>{error}</span>
            </div>
          )}

          <button
            id="btn-login"
            type="submit"
            disabled={loading}
            style={{
              width: '100%',
              justifyContent: 'center',
              padding: '12px 16px',
              fontSize: 14,
              fontWeight: 600,
              borderRadius: 10,
              border: 'none',
              background: 'var(--emerald-primary)',
              color: 'var(--color-accent-ink)',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.75 : 1,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
            }}
          >
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <p
          style={{
            textAlign: 'center',
            marginTop: 22,
            fontSize: 12,
            color: 'var(--text-secondary)',
            lineHeight: 1.55,
          }}
        >
          Use the same credentials as your IBKR / TWS account.
          <br />Account creation is not available.
        </p>
      </section>
    </main>
  );
}
