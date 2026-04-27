import os from 'node:os';
import path from 'node:path';
import fs from 'node:fs';

export const API_BASE_URL = process.env.AGENT_API_URL || 'http://localhost:3002';
export const AGENT_BASE_URL = process.env.AGENT_RUNTIME_URL || 'http://localhost:8001';

export const CONFIG_DIR = path.join(os.homedir(), '.enterprise-agent');
export const TOKEN_PATH = path.join(CONFIG_DIR, 'token');

// Ensure config directory exists
if (!fs.existsSync(CONFIG_DIR)) {
  fs.mkdirSync(CONFIG_DIR, { recursive: true });
}

export function getStoredToken(): string | null {
  try {
    return fs.readFileSync(TOKEN_PATH, 'utf-8').trim();
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  fs.writeFileSync(TOKEN_PATH, token, { mode: 0o600 });
}

export function clearStoredToken(): void {
  try {
    fs.unlinkSync(TOKEN_PATH);
  } catch {
    // ignore if file doesn't exist
  }
}
