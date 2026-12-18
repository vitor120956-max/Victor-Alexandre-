import { useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';

type AuthState = 'checking' | 'open' | 'locked' | 'offline';

/** Gate para o segredo de instalação nos launchers Android/Termux. */
export function InstallationAuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>('checking');
  const [token, setToken] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function check() {
    try {
      const response = await fetch('/api/auth/status', { cache: 'no-store' });
      const payload = await response.json() as { required?: boolean; authenticated?: boolean };
      setState(!payload.required || payload.authenticated ? 'open' : 'locked');
    } catch {
      setState('offline');
    }
  }

  useEffect(() => { void check(); }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token }),
      });
      const payload = await response.json() as { authenticated?: boolean; error?: { message?: string } };
      if (!response.ok || !payload.authenticated) {
        setError(payload.error?.message ?? 'Não foi possível autenticar esta instalação.');
        return;
      }
      setToken('');
      setState('open');
    } catch {
      setError('Backend indisponível. Confira se o Termux ou o serviço Android está em execução.');
    } finally {
      setBusy(false);
    }
  }

  if (state === 'open') return <>{children}</>;

  const panel: React.CSSProperties = {
    width: 'min(100% - 32px, 420px)', margin: '12vh auto', padding: 24,
    border: '1px solid var(--border, #334155)', borderRadius: 16,
    background: 'var(--surface, #111827)', color: 'var(--text, #f8fafc)',
    boxShadow: '0 20px 60px #0005',
  };
  const input: React.CSSProperties = {
    width: '100%', boxSizing: 'border-box', padding: 12, margin: '8px 0 12px',
    borderRadius: 8, border: '1px solid #64748b', background: '#0f172a', color: 'inherit',
  };

  return (
    <main style={panel} aria-live="polite">
      <h1 style={{ marginTop: 0, fontSize: 22 }}>Acesso a esta instalação</h1>
      {state === 'checking' && <p>Verificando o backend…</p>}
      {state === 'offline' && <>
        <p>Não consegui alcançar o backend local.</p>
        <button type="button" onClick={() => { setState('checking'); void check(); }}>Tentar novamente</button>
      </>}
      {state === 'locked' && <form onSubmit={submit}>
        <p>Informe o segredo mostrado pelo terminal do Termux. No APK integrado, o acesso é configurado pelo próprio app.</p>
        <label htmlFor="installation-secret">Segredo da instalação</label>
        <input id="installation-secret" type="password" autoComplete="current-password" required
          value={token} onChange={(event) => setToken(event.target.value)} style={input} />
        {error && <p role="alert" style={{ color: '#fca5a5' }}>{error}</p>}
        <button type="submit" disabled={busy || !token.trim()}>{busy ? 'Verificando…' : 'Desbloquear'}</button>
      </form>}
    </main>
  );
}
