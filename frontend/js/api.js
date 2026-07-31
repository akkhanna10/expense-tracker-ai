import { getToken, clearSession } from './auth.js';
import { API_BASE } from './config.js';

export async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  const token = getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(API_BASE + path, { ...options, headers });

  if (res.status === 401) {
    clearSession();
    location.hash = '#/login';
    throw new Error('Session expired — please sign in again');
  }

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!res.ok) {
    const detail = data && (data.detail || data.message);
    let msg;
    if (typeof detail === 'string') msg = detail;
    else if (Array.isArray(detail)) msg = detail.map((d) => d.msg || String(d)).join('; ');
    else msg = `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}
