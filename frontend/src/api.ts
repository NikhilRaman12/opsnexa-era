const BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export function getStoredToken(): string | null {
  return localStorage.getItem('opsnexa_token');
}

export function setStoredAuth(token: string | null, user: unknown | null) {
  if (token) localStorage.setItem('opsnexa_token', token);
  else localStorage.removeItem('opsnexa_token');
  if (user) localStorage.setItem('opsnexa_user', JSON.stringify(user));
  else localStorage.removeItem('opsnexa_user');
}

export function getStoredUser(): { id: string; email: string; full_name: string; role: string } | null {
  try {
    const raw = localStorage.getItem('opsnexa_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return res.json();
}
