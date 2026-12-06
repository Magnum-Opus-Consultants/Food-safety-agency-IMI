'use client';
// Form v2 (design addendum 08 3.2; R20; Louis Q2, 14 Nov 2026): the number of sterilizer and hand-wash readings each abattoir needs.
// Everyone with record.read sees the numbers; only the regional manager and head office (site.settings.write) get the form to change one,
// with a reason, 1 to 40. A day already open keeps the number it was opened with.
// Louis, 14 Nov 2026: the number follows the facility's OWN internal controls (its quality management system); FSA conforms to them.
// So each number is set with its SOURCE (required): the facility's own document reference, shown with the number and in the history.
// Veritas look (27 Nov 2026): one card per abattoir; per reading the name, the number and its source, then a row of labelled boxes and
// Set (one under the other on a phone), as the app's forms. Look only: the boxes, words and data-testids are unchanged.
import { useEffect, useState } from 'react';
import { api, hhmm } from '../../lib/web-api';

const NAMES = { 'pre.ster': 'Sterilizer readings', 'pre.hw': 'Hand-wash basin readings' };

const SS_CSS = `
.imi-office main.imi-mgr [data-testid=site-settings] > ul > li.imi-ss-card { padding: 0; overflow: hidden; line-height: 1.5; container-type: inline-size; }
.imi-ss-head { display: flex; align-items: center; gap: 8px; padding: 10px 16px; background: var(--chip, #F6F6F6); border-bottom: 1px solid var(--line, #DCDCDC); }
.imi-ss-head b { color: var(--teal, #007890); font-size: 15px; font-weight: 700; letter-spacing: .2px; }
.imi-ss-colon { display: none; }
.imi-ss-item { padding: 14px 16px; }
.imi-ss-item + .imi-ss-item { border-top: 1px solid var(--hair, #ECECEC); }
.imi-ss-now { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.imi-ss-name { font-weight: 600; color: var(--ink, #1D1D1D); }
.imi-office main.imi-mgr .imi-ss-num { display: inline-flex; align-items: center; justify-content: center; min-width: 34px; height: 28px; padding: 0 8px;
  border-radius: 6px; background: var(--teal-soft, #E9F4F6); border: 1px solid var(--teal-line, #CFE6EB); color: var(--teal, #007890); font-family: var(--mono, inherit); font-size: 15px; font-weight: 600; }
.imi-ss-src { flex-basis: 100%; font-size: 13px; color: var(--muted, #6D6D6D); }
.imi-ss-fields { display: grid; grid-template-columns: 120px minmax(0, 1fr) minmax(0, 1.5fr) auto; gap: 10px 12px; align-items: end; margin-top: 12px; }
.imi-ss-f { display: flex; flex-direction: column; gap: 4px; min-width: 0; font-size: 12.5px; font-weight: 600; color: var(--ink-soft, #3C3C3C); }
.imi-office main.imi-mgr .imi-ss-f input { width: 100%; margin: 0; }
.imi-office main.imi-mgr .imi-ss-fields button { min-width: 72px; }
.imi-office main.imi-mgr [data-testid=site-settings] .imi-ss-hist { margin: 0; padding: 10px 16px 12px; border-top: 1px solid var(--hair, #ECECEC); background: var(--wash, #FCFCFC);
  font-size: 13px; color: var(--muted, #6D6D6D); line-height: 1.55; }
.imi-ss-msg { background: var(--card, #fff); border: 1px solid var(--line, #DCDCDC); border-radius: 6px; padding: 10px 14px; color: var(--ink-soft, #3C3C3C); }
/* by the card's own width (wide sidebar, rail or drawer): one row; two rows; one box under the other */
@container (max-width: 720px) { .imi-ss-fields { grid-template-columns: 110px minmax(0, 1fr); } .imi-ss-f-s { grid-column: 1 / -1; } .imi-ss-fields button { grid-column: 1 / -1; justify-self: start; } }
@container (max-width: 480px) {
  .imi-ss-item { padding: 12px; }
  .imi-ss-head, .imi-office main.imi-mgr [data-testid=site-settings] .imi-ss-hist { padding-left: 12px; padding-right: 12px; }
  .imi-ss-fields { grid-template-columns: minmax(0, 1fr); }
  .imi-ss-fields > * { grid-column: 1 / -1; }
  .imi-office main.imi-mgr .imi-ss-fields button { justify-self: stretch; width: 100%; }
}
`;

export default function SiteSettings({ me, tick, auto, setNote }) {
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState({});
  const may = me.permissions.includes('record.read');
  useEffect(() => { if (may) api('manager/site-settings', { auto }).then((r) => setData(r.status === 200 ? r.data : { error: r.status })); }, [may, tick]);
  if (!may) return null;
  async function save(ab, key) {
    const d = draft[`${ab.abattoir_id}|${key}`] || {};
    const r = await api('manager/site-settings/set', { method: 'POST', body: { abattoir_id: ab.abattoir_id, item_key: key, required_readings: Number(d.n), reason: d.reason || '', source_document: d.source || '' } });
    const again = await api('manager/site-settings');
    if (again.status === 200) setData(again.data);
    setNote(r.status === 200 ? `Recorded: ${ab.abattoir_code} ${NAMES[key] || key} = ${d.n} from ${r.data.valid_from}. Days already open keep their number.`
      : `Not recorded (${r.status}): ${(r.data && r.data.detail) || ''}`);
  }
  return (
    <section data-testid="site-settings">
      <style>{SS_CSS}</style>
      <h2>Readings needed per abattoir (form version {data && data.form_version_no ? data.form_version_no : '-'})</h2>
      {!data ? <p className="imi-ss-msg">Loading...</p> : data.error ? <p className="imi-ss-msg">Could not load ({data.error}).</p> : (
        <ul>{data.abattoirs.map((ab) => (
          <li key={ab.abattoir_id} data-testid={`ss-${ab.abattoir_code}`} className="imi-ss-card">
            <div className="imi-ss-head"><b>{ab.abattoir_code}</b><span className="imi-ss-colon">:</span></div>
            {Object.entries(ab.current).map(([k, v]) => (
              <div key={k} className="imi-ss-item">
                <div className="imi-ss-now">
                  <span className="imi-ss-name">{NAMES[k] || k}:</span>
                  <b className="imi-ss-num" data-testid={`ss-${ab.abattoir_code}-${k}`}>{v.required_readings}</b>
                  <span className="imi-ss-src" data-testid={`ss-src-${ab.abattoir_code}-${k}`}>({v.source_document ? `source: ${v.source_document}` : 'form default, no facility document'})</span>
                </div>
                {data.can_set ? (
                  <div className="imi-ss-fields">
                    <label className="imi-ss-f imi-ss-f-n">New number
                      <input aria-label={`New number, ${ab.abattoir_code} ${NAMES[k] || k}`} data-testid={`ss-n-${ab.abattoir_code}-${k}`} size={3} inputMode="numeric"
                        value={(draft[`${ab.abattoir_id}|${k}`] || {}).n || ''} onChange={(e) => setDraft({ ...draft, [`${ab.abattoir_id}|${k}`]: { ...(draft[`${ab.abattoir_id}|${k}`] || {}), n: e.target.value } })} /></label>
                    <label className="imi-ss-f imi-ss-f-r">Reason
                      <input aria-label={`Reason, ${ab.abattoir_code} ${NAMES[k] || k}`} data-testid={`ss-r-${ab.abattoir_code}-${k}`} placeholder="Why (required)"
                        value={(draft[`${ab.abattoir_id}|${k}`] || {}).reason || ''} onChange={(e) => setDraft({ ...draft, [`${ab.abattoir_id}|${k}`]: { ...(draft[`${ab.abattoir_id}|${k}`] || {}), reason: e.target.value } })} /></label>
                    <label className="imi-ss-f imi-ss-f-s">Source
                      <input aria-label={`Source: the facility's own document reference, ${ab.abattoir_code} ${NAMES[k] || k}`} data-testid={`ss-s-${ab.abattoir_code}-${k}`} maxLength={300}
                        placeholder="Source: facility document, e.g. QMS procedure no. and version (required)"
                        value={(draft[`${ab.abattoir_id}|${k}`] || {}).source || ''} onChange={(e) => setDraft({ ...draft, [`${ab.abattoir_id}|${k}`]: { ...(draft[`${ab.abattoir_id}|${k}`] || {}), source: e.target.value } })} /></label>
                    <button data-testid={`ss-go-${ab.abattoir_code}-${k}`} onClick={() => save(ab, k)}>Set</button>
                  </div>
                ) : null}
              </div>
            ))}
            {ab.history.length ? <div data-testid={`ss-hist-${ab.abattoir_code}`} className="imi-ss-hist">History: {ab.history.map((h) => `${NAMES[h.item_key] || h.item_key} ${h.required_readings} from ${h.valid_from} (${h.set_by}, ${hhmm(h.set_at)}: ${h.reason}; source: ${h.source_document || 'not recorded'})`).join('; ')}</div> : null}
          </li>
        ))}</ul>
      )}
    </section>
  );
}
