// The manager page's calls to Django (through this front end's own /api address). Session cookie + CSRF token.
function csrf() {
  const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : '';
}

// auto: true marks a call the page's own timer makes (not a person at the screen); the server leaves the idle clock alone.
export async function api(path, { method = 'GET', body, auto = false } = {}) {
  const res = await fetch('/api/v1/' + path, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', ...(method !== 'GET' ? { 'X-CSRFToken': csrf() } : {}), ...(auto && method === 'GET' ? { 'X-IMI-Auto-Refresh': '1' } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch { data = {}; }
  return { status: res.status, data };
}

export async function ensureCsrf() { await api('auth/csrf'); }

export function hhmm(iso) {
  if (!iso) return '';
  const m = String(iso).match(/T(\d\d:\d\d)/);
  return m ? m[1] : iso;
}
