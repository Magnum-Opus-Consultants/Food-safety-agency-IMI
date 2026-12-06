'use client';
import { useEffect, useState } from 'react';
import { PlainPage } from './plain-look';

// Item 1b: one page that asks the Django program "are you alive, and can you reach your database?"
export default function Home() {
  const [state, setState] = useState({ status: 'checking' });

  useEffect(() => {
    let live = true;
    fetch('/api/healthz', { cache: 'no-store' })
      .then(async (res) => ({ http: res.status, body: await res.json() }))
      .then(({ http, body }) => live && setState({ status: http === 200 && body.ok ? 'ok' : 'down', body }))
      .catch(() => live && setState({ status: 'unreachable' }));
    return () => { live = false; };
  }, []);

  const text = {
    checking: 'Checking the server...',
    ok: 'Server: working. Database: working.',
    down: 'Server: answering, but the database is not.',
    unreachable: 'Server: not reachable.',
  }[state.status];

  // Louis's look (28 Nov 2026, plain-look.js): the same words and data-testids in a white card; green when working, red when not
  const tone = state.status === 'ok' ? ' ok' : state.status === 'checking' ? '' : ' bad';
  return (
    <PlainPage kicker="Food Safety Agency · IMI platform">
      <h1>IMI platform</h1>
      <p data-testid="health" className={`imi-plain-state${tone}`}>{text}</p>
      {state.body && <p data-testid="version" className="imi-plain-muted">Version {state.body.version}</p>}
    </PlainPage>
  );
}
