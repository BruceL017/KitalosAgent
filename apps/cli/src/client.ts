import { API_BASE_URL, AGENT_BASE_URL, getStoredToken } from './config.js';

async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const token = getStoredToken();

  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  if (!res.ok) {
    const text = await res.text();
    if (res.status === 401) {
      throw new Error(`Authentication required. Please run 'agent login' first.`);
    }
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

async function agentFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const url = `${AGENT_BASE_URL}${path}`;
  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Agent ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export { apiFetch, agentFetch };
