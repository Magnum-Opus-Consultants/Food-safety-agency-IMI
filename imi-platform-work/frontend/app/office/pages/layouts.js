'use client';
// Office website tab "Report layouts" (under More): Louis's design (renderLayouts in IMI website mock-up - DEMO COPY for Department,
// 6 Nov 2026). "Report layouts are FSA's internal design work": head office, the IMI manager, the CEO and the regional managers; hidden
// from the PEO, the NEO and industry (the frame hides the tab, the server refuses them). The table and the two cards are server texts
// (officecontent ContentBlock) loaded from the design's own wording; head office (texts.manage) keeps them up to date here, each save
// with who, when and a history. Contract: ../OFFICE-BUILD-CONTRACT.md
import { useCallback, useState } from 'react';
import { api } from '../../../lib/web-api';
import { Rich, TextBlockEditor, useLoadWhenShown } from './compliance';

export default function LayoutsPage({ setNote }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [editing, setEditing] = useState(false);

  const load = useCallback(async () => {
    const r = await api('office/officecontent/layouts');
    if (r.status === 200) { setData(r.data); setErr(''); } else setErr(r.data.detail || `The report layouts could not be read (${r.status}).`);
  }, []);
  const [rootRef] = useLoadWhenShown(load);

  const replace = (b) => setData((d) => ({ ...d, blocks: d.blocks.map((x) => (x.key === b.key ? b : x)) }));
  const byKey = Object.fromEntries(((data && data.blocks) || []).map((b) => [b.key, b]));
  const parts = byKey['layouts.parts'];
  const national = byKey['layouts.national'];
  const todo = byKey['layouts.todo'];
  const editor = (b) => (editing && b ? <TextBlockEditor key={`${b.key}-${b.version}`} block={b} onSaved={replace} setNote={setNote} /> : null);

  return (
    <div data-testid="page-layouts" ref={rootRef}>
      <h2>{parts ? parts.title : 'Report layouts (draft)'}</h2>
      {err ? <div className="note" role="alert" data-testid="layouts-error">{err}</div> : null}
      {!data && !err ? <p className="small">Loading...</p> : null}
      {parts ? (
        <div className="card scroll" style={{ padding: 0 }}>
          <table data-testid="layout-table"><tbody>
            <tr><th>Part</th><th>Today</th><th>In the platform</th></tr>
            {parts.items.map((r, i) => <tr key={i}><td><b>{r[0]}</b></td><td>{r[1]}</td><td>{r[2]}</td></tr>)}
          </tbody></table>
        </div>
      ) : null}
      {editing && parts ? <div className="card">{editor(parts)}</div> : null}
      <div className="grid g2">
        {national ? <div className="card"><h3>{national.title}</h3>{national.items.map((p, i) => <p key={i}>{p}</p>)}{editor(national)}</div> : null}
        {todo ? <div className="card"><h3>{todo.title}</h3><ul>{todo.items.map((x, i) => <li key={i}><Rich text={x} /></li>)}</ul>{editor(todo)}</div> : null}
      </div>
      {data && data.can_manage ? (
        <div className="toolbar" data-testid="layouts-texts-manage" style={{ marginTop: 16 }}>
          <button className="btn ghost small" data-testid="layouts-texts-edit" onClick={() => setEditing((e) => !e)}>{editing ? 'Stop changing the layouts' : 'Keep these layouts up to date (head office)'}</button>
          {editing ? <span className="small">Change a part and save it: everyone sees the new text at once, and its history keeps who changed what, when.</span> : null}
        </div>
      ) : null}
    </div>
  );
}
