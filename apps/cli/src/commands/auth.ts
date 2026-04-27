import { apiFetch } from '../client.js';
import { setStoredToken, clearStoredToken, getStoredToken } from '../config.js';

export async function login(email: string, password: string) {
  const result = await apiFetch<{ token: string }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(result.token);
  console.log(`Logged in as ${email}`);
}

export function logout() {
  clearStoredToken();
  console.log('Logged out successfully');
}

export async function whoami() {
  const token = getStoredToken();
  if (!token) {
    console.log('Not logged in. Run `agent login` first.');
    return;
  }

  const user = await apiFetch<{ id?: string | number; email?: string; name?: string; role?: string }>('/api/auth/me');
  console.log(`User: ${user.email || user.name || user.id}`);
  if (user.role) console.log(`Role: ${user.role}`);
  if (user.id) console.log(`ID: ${user.id}`);
}
