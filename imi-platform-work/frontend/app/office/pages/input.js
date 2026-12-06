'use client';
// Office website tab "Your input": Louis's design (renderInput in IMI website mock-up - DEMO COPY for Department, 6 Nov 2026).
// FSA's internal notes area ("Louis and FSA staff"): head office, the IMI manager, the CEO and the regional managers; hidden from the
// PEO, the NEO and industry (the frame hides the tab, the server refuses them). A note (topic, text, files or photos) is saved on the
// server with who and when, and is never changed or deleted afterwards. The design's "(demo)" labels and its "nothing is saved" lines
// are gone because the note IS saved now. The small number on the tab is the number of notes (the design's NOTES.length).
// Contract: ../OFFICE-BUILD-CONTRACT.md
import { useCallback, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { useLoadWhenShown } from './compliance';

// the design's NOTE_TOPICS (the server sends the same list and checks it)
const NOTE_TOPICS = ['Reports and deadlines', 'Department / DoA', 'PEOs and provinces', 'Inspectors and structure', 'Non-conformance types', 'Contracts and payment', 'Other'];

export async function count({ api: call }) {
  const r = await call('office/officecontent/notes');
  return r.status === 200 ? r.data.count : null;
}

function csrf() {
  const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : '';
}

function noteLine(n) {
  return `[${n.topic}] ${n.text}\n${n.who} · ${n.when}${n.files.length ? ` · attached: ${n.files.map((f) => f.name).join(', ')}` : ''}`;
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* the older way below */ }
  try {
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.top = '-1000px';
    document.body.appendChild(ta); ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch { return false; }
}

export default function InputPage({ setNote }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [topic, setTopic] = useState(NOTE_TOPICS[0]);
  const [text, setText] = useState('');
  const [files, setFiles] = useState([]);
  const [filter, setFilter] = useState('');
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    const r = await api('office/officecontent/notes');
    if (r.status === 200) { setData(r.data); setErr(''); } else setErr(r.data.detail || `The notes could not be read (${r.status}).`);
  }, []);
  const [rootRef] = useLoadWhenShown(load);

  const topics = (data && data.topics) || NOTE_TOPICS;
  const limits = (data && data.limits) || { files: 5, file_mb: 10 };
  const notes = (data && data.notes) || [];
  const list = notes.filter((n) => !filter || n.topic === filter);
  const canWrite = !!(data && data.can_write);

  async function add() {
    if (busy) return;
    if (!text.trim() && !files.length) { setNote('Type a note or load a file first.'); return; }
    if (files.length > limits.files) { setNote(`At most ${limits.files} files on one note.`); return; }
    const big = files.find((f) => f.size > limits.file_mb * 1024 * 1024);
    if (big) { setNote(`${big.name} is larger than ${limits.file_mb} MB.`); return; }
    setBusy(true);
    const fd = new FormData();
    fd.append('topic', topic);
    fd.append('text', text);
    files.forEach((f) => fd.append('files', f, f.name));
    let status = 0; let body = {};
    try {
      const res = await fetch('/api/v1/office/officecontent/notes/add', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'X-CSRFToken': csrf() }, body: fd });
      status = res.status;
      try { body = await res.json(); } catch { body = {}; }
    } catch { status = 0; }
    setBusy(false);
    if (status === 201) {
      setText(''); setFiles([]);
      if (fileRef.current) fileRef.current.value = '';
      await load();
      setNote(`Note added and saved${body.note && body.note.files.length ? ` with ${body.note.files.length} file(s)` : ''}. It is kept for FSA and shown on laptop, phone and tablet.`);
      return;
    }
    setNote(body.detail || (status === 413 ? 'The files are too large for the server to take.' : status ? `The note was not saved (${status}).` : 'The note was not saved: the server could not be reached.'));
  }

  async function copyAll() {
    if (!notes.length) { setNote('There are no notes to copy yet.'); return; }
    const ok = await copyText(`Your input: ${notes.length} note(s)\n\n${notes.map(noteLine).join('\n\n')}\n`);
    setNote(ok ? `All ${notes.length} notes copied: paste them where you need them.` : 'This browser did not allow copying. Select the notes on the page and copy them instead.');
  }

  return (
    <div data-testid="page-input" ref={rootRef}>
      <h2>Your input</h2>
      {err ? <div className="note" role="alert" data-testid="input-error">{err}</div> : null}
      <div className="grid g2">
        <div className="card form" data-testid="note-form"><h3>New note</h3>
          <label htmlFor="noteTopic">Topic</label>
          <select id="noteTopic" data-testid="note-topic" value={topic} onChange={(e) => setTopic(e.target.value)}>{topics.map((t) => <option key={t}>{t}</option>)}</select>
          <label htmlFor="noteText">Your note</label>
          <textarea id="noteText" data-testid="note-text" placeholder="Type your note" value={text} onChange={(e) => setText(e.target.value)} />
          <label htmlFor="noteFile">Load a file or photo</label>
          <input type="file" id="noteFile" data-testid="note-file" multiple ref={fileRef} onChange={(e) => setFiles(Array.from(e.target.files || []))} />
          <div className="small">Saved with the note: up to {limits.files} files, {limits.file_mb} MB each.</div>
          {files.length ? <div className="note" data-testid="note-files">Ready to attach: {files.map((f) => f.name).join(', ')}</div> : null}
          <div style={{ marginTop: 12, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn" data-note-add data-testid="note-add" disabled={busy || !canWrite} onClick={add}>{busy ? 'Saving...' : 'Add note'}</button>
            <button className="btn ghost" data-note-copy data-testid="note-copy" disabled={!data} onClick={copyAll}>Copy all notes</button>
          </div>
        </div>
        <div className="card"><div className="row"><h3>Notes so far ({list.length})</h3><span><label htmlFor="noteTopicFilter" className="small">Show </label><select id="noteTopicFilter" data-testid="note-filter" value={filter} onChange={(e) => setFilter(e.target.value)}><option value="">All topics</option>{topics.map((t) => <option key={t}>{t}</option>)}</select></span></div>
          <div className="notes" data-testid="note-list">
            {!data && !err ? <p className="small">Loading...</p>
              : list.length ? list.map((n) => (
                <p key={n.id} data-testid="note-item"><span className="pill grey">{n.topic}</span> {n.text}<br /><span className="small">{n.who} · {n.when}{n.files.length ? <> · attached: {n.files.map((f, i) => (
                  <span key={f.id}>{i ? ', ' : ''}{f.has_file ? <a href={`/api/v1/office/officecontent/notes/file?id=${f.id}`} data-testid="note-file-link" style={{ color: 'var(--brand)' }}>{f.name}</a> : f.name}</span>
                ))}</> : null}</span></p>
              )) : <p className="small">No notes for this topic.</p>}
          </div>
        </div>
      </div>
    </div>
  );
}
