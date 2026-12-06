'use client';
// Item 14: correction requests. The assistant regional manager or the regional manager approves or rejects; the
// requester never sees the buttons for their own request (and the server and the database refuse it anyway).
// Veritas look (27 Nov 2026): each request is a card: the item, the value now and the value asked side by side, who and why, then the
// note box and the buttons in one row (one under the other on a phone). Look only: the words, boxes and data-testids are unchanged.
import { useEffect, useState } from 'react';
import { api, hhmm } from '../../lib/web-api';

// Louis, section 2A: the answer and its values in the inspector's words (what, current_text, proposed_text: backend/ledger/words.py);
// show() only for an older server
const show = (v) => (v ? Object.entries(v).map(([k, x]) => `${k} ${x}`).join(', ') : '(empty)');

// The cards of "Changes waiting for you to settle" (extras.js) and of "Correction requests" share this look.
export const X_CSS = `
.imi-office main.imi-mgr li.imi-x-card { padding: 14px 16px; line-height: 1.5; container-type: inline-size; }
.imi-x-head { font-weight: 600; color: var(--ink, #1D1D1D); margin: 0 0 8px; }
.imi-x-p { display: none; }
.imi-x-vals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0 0 10px; }
.imi-x-val { border: 1px solid var(--line, #DCDCDC); border-radius: 6px; padding: 8px 12px; background: var(--chip, #F6F6F6); min-width: 0; }
.imi-x-val.is-new { background: var(--amber-soft, #FFF4E0); border-color: var(--amber-line, #E8C88A); }
.imi-x-cap { display: block; font-size: 12px; font-weight: 600; color: var(--muted, #6D6D6D); line-height: 1.4; }
.imi-x-val.is-new .imi-x-cap { color: var(--amber, #8A5A00); }
.imi-office main.imi-mgr .imi-x-val b { font-weight: 700; }
.imi-x-who { display: block; font-size: 12.5px; color: var(--muted, #6D6D6D); }
.imi-x-meta { font-size: 13.5px; color: var(--ink-soft, #3C3C3C); margin: 0 0 10px; }
.imi-x-acts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding-top: 12px; border-top: 1px solid var(--hair, #ECECEC); }
.imi-office main.imi-mgr .imi-x-acts input { flex: 1 1 220px; min-width: 0; margin: 0; }
.imi-x-own { display: inline-block; font-size: 13px; color: var(--muted, #6D6D6D); background: var(--chip, #F6F6F6); border: 1px solid var(--line, #DCDCDC); border-radius: 8px; padding: 4px 10px; }
.imi-x-empty { background: var(--card, #fff); border: 1px solid var(--line, #DCDCDC); border-radius: 6px; padding: 10px 14px; color: var(--ink-soft, #3C3C3C); }
@container (max-width: 560px) {
  .imi-x-vals { grid-template-columns: minmax(0, 1fr); }
  .imi-office main.imi-mgr .imi-x-acts > * { flex: 1 1 100%; width: 100%; }
}
@media (max-width: 699px) { .imi-office main.imi-mgr li.imi-x-card { padding: 12px; } }
`;

export default function Corrections({ me, refresh, tick, auto, setNote }) {
  const [list, setList] = useState(null);
  const [notes, setNotes] = useState({});
  const may = me.permissions.includes('correction.decide');
  useEffect(() => { if (may) api('manager/corrections', { auto }).then((r) => setList(r.status === 200 ? r.data.corrections : [])); }, [may, tick]);
  if (!may) return null;
  async function decide(id, verb) {
    const r = await api(`manager/corrections/${id}/${verb}`, { method: 'POST', body: { note: notes[id] || '' } });
    setNote(r.status === 200 ? (verb === 'approve' ? 'The correction was approved.' : 'The correction was rejected.') : `Not recorded (${r.status}).`);
    refresh();
  }
  return (
    <section data-testid="corrections">
      <style>{X_CSS}</style>
      <h2>Correction requests</h2>
      {!list ? <p className="imi-x-empty">Loading...</p> : list.length === 0 ? <p data-testid="corrections-empty" className="imi-x-empty">No correction requests.</p> : (
        <ul>{list.map((c) => (
          <li key={c.request_id} data-testid={`corr-${c.request_id}`} className="imi-x-card">
            <div className="imi-x-head">{c.abattoir_code} {c.record_date ? `${c.record_date} ` : ''}{c.shift}, {c.what || `${c.item_key} #${c.slot}`}<span className="imi-x-p">:</span></div>
            <div className="imi-x-vals">
              <div className="imi-x-val"><span className="imi-x-cap">now</span> <b>{c.current_text ?? show(c.current)}</b><span className="imi-x-p">,</span></div>
              <div className="imi-x-val is-new"><span className="imi-x-cap">asked</span> <b>{c.proposed_text ?? show(c.proposed)}</b><span className="imi-x-p">,</span></div>
            </div>
            <div className="imi-x-meta">by {c.requested_by} at {hhmm(c.requested_at)}. Why: {c.reason}</div>
            {c.can_decide ? (
              <div className="imi-x-acts">
                <input aria-label="Note" data-testid={`corr-note-${c.request_id}`} value={notes[c.request_id] || ''} onChange={(e) => setNotes({ ...notes, [c.request_id]: e.target.value })} placeholder="Note" />
                <button data-testid={`corr-approve-${c.request_id}`} onClick={() => decide(c.request_id, 'approve')}>Approve</button>
                <button data-testid={`corr-reject-${c.request_id}`} onClick={() => decide(c.request_id, 'reject')}>Reject</button>
              </div>
            ) : <span data-testid={`corr-own-${c.request_id}`} className="imi-x-own">(your own request: someone else decides)</span>}
          </li>
        ))}</ul>
      )}
    </section>
  );
}
