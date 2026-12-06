'use client';
// Office website tab "Compliance": Louis's design (renderCompliance in IMI website mock-up - DEMO COPY for Department, 6 Nov 2026).
// Louis, 7 Nov 2026: "put all legal and other description in a separate button, name it Compliance, with all terms and conditions in
// there". Shown to every role. Sections 1-4 and section 5 (the notes taken off each page) are server texts (officecontent ContentBlock),
// loaded from the design's own wording; head office (texts.manage) keeps them up to date here, each save with who, when and a history.
// Section 5 lists only the pages the signed-in role sees (the server leaves out the others, as the design does).
// Contract: ../OFFICE-BUILD-CONTRACT.md. Also exports the small pieces Report layouts and Questions use (Rich, Li, HistPanel, TextBlockEditor).
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';

// The frame mounts every section at sign-in and keeps it (hidden when not shown). load() runs once at mount, and again when the section
// is opened later (it becomes visible) if what it shows is older than 30 seconds: never on a timer.
export function useLoadWhenShown(load) {
  const ref = useRef(null);
  const last = useRef(0);
  const run = useCallback(async () => { last.current = Date.now(); await load(); }, [load]);
  useEffect(() => {
    run();
    const el = ref.current;
    if (!el || typeof IntersectionObserver === 'undefined') return undefined;
    let shown = false;
    const io = new IntersectionObserver((entries) => {
      const now = entries.some((e) => e.isIntersecting);
      if (now && !shown && Date.now() - last.current > 30000) run();
      shown = now;
    });
    io.observe(el);
    return () => io.disconnect();
  }, [run]);
  return [ref, run];
}

const SECTION_IDS = { 'comp.legal': 'comp-legal', 'comp.privacy': 'comp-privacy', 'comp.terms': 'comp-terms', 'comp.rules': 'comp-rules' };

// The design's <b>bold</b> lead of a line is stored as **bold**: shown bold, never as HTML.
export function Rich({ text }) {
  const parts = String(text || '').split('**');
  return <>{parts.map((p, i) => (i % 2 ? <b key={i}>{p}</b> : p))}</>;
}

// the design's li(): <ul style="margin:6px 0 0 18px;padding:0"><li style="margin:4px 0">...</li></ul>
export function Li({ items }) {
  return (
    <ul style={{ margin: '6px 0 0 18px', padding: 0 }}>
      {(items || []).map((x, i) => <li key={i} style={{ margin: '4px 0' }}><Rich text={x} /></li>)}
    </ul>
  );
}

// the design's histPanel(): "History of this record: who did what, when"
export function HistPanel({ lines }) {
  const list = lines || [];
  return (
    <div className="histpanel" data-testid="hist-panel">
      <h4>History of this record: who did what, when</h4>
      <ul className="hist">
        {list.length
          ? list.map((h, i) => <li key={i} data-testid="hist-line"><b>{h.when} · {h.who}</b>{h.what}</li>)
          : <li data-testid="hist-line"><b>-</b>Nothing recorded yet.</li>}
      </ul>
      <div className="small" data-testid="hist-server">FSA&apos;s server writes each line when the change is saved; nobody can change or delete it.</div>
    </div>
  );
}

function toLines(block) {
  return (block.items || []).map((x) => (Array.isArray(x) ? x.join(' | ') : x)).join('\n');
}

function fromLines(kind, text) {
  const lines = String(text || '').split('\n').map((s) => s.trim()).filter(Boolean);
  if (kind !== 'table') return { items: lines };
  const items = [];
  for (let i = 0; i < lines.length; i += 1) {
    const cells = lines[i].split('|').map((s) => s.trim());
    if (cells.length !== 3) return { error: `Row ${i + 1} needs three parts split by |: part | today | in the platform.` };
    items.push(cells);
  }
  return { items };
}

// Head office keeps one text up to date. The server refuses a save over somebody else's newer one (409) and says who changed it.
export function TextBlockEditor({ block, withNote, onSaved, setNote }) {
  const [title, setTitle] = useState(block.title);
  const [grey, setGrey] = useState(block.note || '');
  const [lines, setLines] = useState(toLines(block));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const id = `ed-${block.key.replace(/[^a-z0-9]/gi, '-')}`;
  const help = block.kind === 'table'
    ? 'Rows: one row on each line, the three parts split by | (part | today | in the platform)'
    : block.kind === 'text'
      ? 'Text: one paragraph on each line'
      : 'Lines: one on each line; put **two stars** around words to show them in bold';
  async function save() {
    const p = fromLines(block.kind, lines);
    if (p.error) { setMsg(p.error); return; }
    setBusy(true); setMsg('');
    const r = await api('office/officecontent/texts/save', { method: 'POST', body: { key: block.key, title, note: withNote ? grey : block.note, items: p.items, version: block.version } });
    setBusy(false);
    if (r.status === 200) {
      onSaved(r.data.block);
      setNote(r.data.changed ? `Saved: "${r.data.block.title}" (version ${r.data.block.version}). Everyone sees the new text now.` : 'Nothing was changed.');
      return;
    }
    // somebody saved a newer text meanwhile: the editor opens again on that one (it remounts), and the line under the role says why
    if (r.status === 409 && r.data.block) { setNote(r.data.detail); onSaved(r.data.block); return; }
    setMsg(r.data.detail || `Not saved (${r.status}).`);
  }
  return (
    <div className="form" data-testid="text-editor" data-key={block.key} style={{ marginTop: 12 }}>
      <label htmlFor={`${id}-t`}>Title</label>
      <input type="text" id={`${id}-t`} data-testid="editor-title" value={title} onChange={(e) => setTitle(e.target.value)} />
      {withNote ? <><label htmlFor={`${id}-n`}>Grey note under the title (leave empty for none)</label>
        <textarea id={`${id}-n`} data-testid="editor-note" value={grey} onChange={(e) => setGrey(e.target.value)} /></> : null}
      <label htmlFor={`${id}-l`}>{help}</label>
      <textarea id={`${id}-l`} data-testid="editor-lines" rows={Math.min(24, lines.split('\n').length + 3)} value={lines} onChange={(e) => setLines(e.target.value)} />
      <div style={{ marginTop: 12, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <button className="btn small" data-testid="editor-save" disabled={busy} onClick={save}>{busy ? 'Saving...' : 'Save this text'}</button>
        <button className="btn ghost small" data-testid="editor-undo" disabled={busy} onClick={() => { setTitle(block.title); setGrey(block.note || ''); setLines(toLines(block)); setMsg(''); }}>Undo my changes</button>
      </div>
      {msg ? <div className="alert" role="alert" data-testid="editor-msg">{msg}</div> : null}
      <div className="small" style={{ marginTop: 8 }}>Version {block.version}, last saved by {block.changed_by} on {block.changed_at}.</div>
      <HistPanel lines={block.history} />
    </div>
  );
}

export default function CompliancePage({ setNote }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [editing, setEditing] = useState(false);

  const load = useCallback(async () => {
    const r = await api('office/officecontent/compliance');
    if (r.status === 200) { setData(r.data); setErr(''); } else setErr(r.data.detail || `The compliance texts could not be read (${r.status}).`);
  }, []);
  const [rootRef] = useLoadWhenShown(load);

  // a saved (or refused, newer) block replaces the one on the page
  const replace = (b) => setData((d) => ({ ...d, sections: d.sections.map((x) => (x.key === b.key ? b : x)), page_notes: d.page_notes.map((x) => (x.key === b.key ? b : x)) }));

  const sections = data ? data.sections : [];
  const groups = data ? data.page_notes : [];
  const shown = editing ? groups : groups.filter((g) => g.items.length);
  return (
    <div data-testid="page-compliance" ref={rootRef}>
      <h2>Compliance</h2><p className="sub" data-keep>The legal basis, privacy, the terms and conditions of use, how the figures are worked out, and the notes that used to sit on each page. Everything here is for reading; nothing on this page changes any record.</p>
      <div className="toolbar"><a href="#comp-legal" className="btn ghost small">Legal basis</a> <a href="#comp-privacy" className="btn ghost small">Privacy</a> <a href="#comp-terms" className="btn ghost small">Terms and conditions</a> <a href="#comp-rules" className="btn ghost small">How figures are worked out</a> <a href="#comp-notes" className="btn ghost small">Notes from the pages</a></div>
      {err ? <div className="note" role="alert" data-testid="comp-error">{err}</div> : null}
      {!data && !err ? <p className="small">Loading...</p> : null}
      {sections.map((s) => (
        <div id={SECTION_IDS[s.key] || s.key} key={s.key}>
          <div className="card" data-testid="comp-sec"><h3>{s.title}</h3>
            {s.note ? <div className="note" style={{ margin: '0 0 8px' }}>{s.note}</div> : null}
            <Li items={s.items} />
            {editing ? <TextBlockEditor key={`${s.key}-${s.version}`} block={s} withNote onSaved={replace} setNote={setNote} /> : null}
          </div>
        </div>
      ))}
      {data ? (
        <div id="comp-notes" className="card" data-testid="comp-notes"><h3>5. Notes from the pages</h3><p className="small" style={{ margin: '0 0 8px' }}>The explanatory text that was taken off each page, so the pages stay clean.</p>
          {shown.length
            ? shown.map((g) => (
              <details key={g.key} style={{ margin: '6px 0' }} data-testid="comp-note-group" data-tab={g.tab}>
                <summary><b>{g.title}</b> <span className="small">({g.items.length})</span></summary>
                <Li items={g.items} />
                {editing ? <TextBlockEditor key={`${g.key}-${g.version}`} block={g} onSaved={replace} setNote={setNote} /> : null}
              </details>
            ))
            : <div className="note">No notes were found.</div>}
        </div>
      ) : null}
      {data && data.can_manage ? (
        <div className="toolbar" data-testid="comp-texts-manage">
          <button className="btn ghost small" data-testid="comp-texts-edit" onClick={() => setEditing((e) => !e)}>{editing ? 'Stop changing the texts' : 'Keep these texts up to date (head office)'}</button>
          {editing ? <span className="small">Change a text and save it: everyone sees the new text at once, and its history keeps who changed what, when.</span> : null}
        </div>
      ) : null}
    </div>
  );
}
