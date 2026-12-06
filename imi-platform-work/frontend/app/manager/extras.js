'use client';
// Item 13: held conflicts with the regional manager's two buttons. Item 14 adds correction requests here.
// Veritas look (27 Nov 2026): each held change is a card: the item, the current value and the held value side by side (the held one in
// the notice amber: "check this"), then the note box and the two buttons in one row (one under the other on a phone). Look only.
import { useEffect, useState } from 'react';
import { api, hhmm } from '../../lib/web-api';
import Corrections, { X_CSS } from './corrections';

// Louis, section 2A: the answer and its values in the inspector's words (what, text: backend/ledger/words.py); show() only for an older server
const show = (v) => (v ? Object.entries(v).map(([k, x]) => `${k} ${x}`).join(', ') : '(empty)');

export function Conflicts({ me, refresh, tick, auto, setNote }) {
  const [list, setList] = useState(null);
  const [notes, setNotes] = useState({});
  const may = me.permissions.includes('conflict.settle');
  useEffect(() => { if (may) api('manager/conflicts', { auto }).then((r) => setList(r.status === 200 ? r.data.conflicts : [])); }, [may, tick]);
  if (!may) return null;
  async function settle(id, outcome) {
    const r = await api(`manager/conflicts/${id}/settle`, { method: 'POST', body: { outcome, note: notes[id] || '' } });
    setNote(r.status === 200 ? (outcome === 'apply_held' ? 'The held change was applied.' : 'The current value was kept.') : `Not settled (${r.status}).`);
    refresh();
  }
  return (
    <section data-testid="conflicts">
      <style>{X_CSS}</style>
      <h2>Changes waiting for you to settle</h2>
      {!list ? <p className="imi-x-empty">Loading...</p> : list.length === 0 ? <p data-testid="conflicts-empty" className="imi-x-empty">Nothing to settle.</p> : (
        <ul>{list.map((c) => (
          <li key={c.case_id} data-testid={`conflict-${c.case_id}`} className="imi-x-card">
            <div className="imi-x-head">{c.abattoir_code} {c.record_date ? `${c.record_date} ` : ''}{c.shift}, {c.what || `${c.item_key} #${c.slot}`}<span className="imi-x-p">:</span></div>
            <div className="imi-x-vals">
              <div className="imi-x-val"><span className="imi-x-cap">current</span> <b>{c.current.text ?? show(c.current.value)}</b> <span className="imi-x-who">({c.current.by}, {hhmm(c.current.entered_at)})</span><span className="imi-x-p">;</span></div>
              <div className="imi-x-val is-new"><span className="imi-x-cap">held</span> <b>{c.held.text ?? show(c.held.value)}</b> <span className="imi-x-who">({c.held.by}, {hhmm(c.held.entered_at)})</span><span className="imi-x-p">.</span></div>
            </div>
            <div className="imi-x-acts">
              <input aria-label="Note" data-testid={`settle-note-${c.case_id}`} value={notes[c.case_id] || ''} onChange={(e) => setNotes({ ...notes, [c.case_id]: e.target.value })} placeholder="Note (why)" />
              <button data-testid={`settle-apply-${c.case_id}`} onClick={() => settle(c.case_id, 'apply_held')}>Apply the held change</button>
              <button data-testid={`settle-keep-${c.case_id}`} onClick={() => settle(c.case_id, 'keep_current')}>Keep the current value</button>
            </div>
          </li>
        ))}</ul>
      )}
    </section>
  );
}

export default function ManagerExtras(props) {
  return (<><Conflicts {...props} /><Corrections {...props} /></>);
}
