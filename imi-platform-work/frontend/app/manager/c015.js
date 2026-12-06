'use client';
// Batch A part 2, A3b (addendum 11 3.1): McAuley's Notifiable Disease Report (C015) printed in the form's layout, filled with what the day
// holds. Revision as printed on the form (V-002). Personal contact lines are blank, to be handwritten: the app keeps no contact details.
// The app never sends it: the inspector submits it to the provincial authority as today.
// Veritas look (27 Nov 2026): the form's header as a document head, the blank-lines note in the notice amber, the outbreak table full
// width, Print and Close in a footer. On paper (27 Nov 2026): while the C015 is open, ONLY the C015 is printed (not the office page
// around it, as the CAR print), without its buttons. Look only: every word, line and data-testid is unchanged.

const LINE = { borderBottom: '1px solid #333', minHeight: 22, padding: '2px 4px' };

const F_CSS = `
.imi-office main.imi-mgr section[data-testid=c015] { padding: 0; overflow: hidden; }
.imi-15-body { padding: 16px 18px 6px; }
.imi-15-head { border-collapse: collapse; margin: 0 0 10px; font-size: 13px; }
.imi-15-head td { padding: 2px 14px 2px 0; vertical-align: top; }
.imi-15-head td:first-child { color: var(--muted, #6D6D6D); white-space: nowrap; }
.imi-15-head tr:first-child td { padding-bottom: 6px; font-size: 16px; color: var(--ink, #1D1D1D); letter-spacing: .3px; }
.imi-office main.imi-mgr section[data-testid=c015] .imi-15-body > p { margin: 8px 0; }
.imi-office main.imi-mgr p.imi-15-proc { font-size: 13px; color: var(--muted, #6D6D6D); }
.imi-office main.imi-mgr p.imi-15-note { padding: 8px 12px; border-radius: 8px; border-left: 4px solid var(--amber-line, #E8C88A); background: var(--amber-soft, #FFF4E0); color: var(--amber, #8A5A00); font-weight: 500; }
.imi-office main.imi-mgr section[data-testid=c015] .imi-15-body p.imi-15-sec { margin: 14px 0 4px; font-size: 14.5px; }
.imi-15-lines td { padding-top: 3px; padding-bottom: 3px; }
.imi-office main.imi-mgr section[data-testid=c015] .imi-scroll { border: 0; border-radius: 0; margin: 4px 0; }
.imi-office main.imi-mgr table[data-testid=c015-outbreak] { width: 100%; font-size: 13px; }
.imi-office main.imi-mgr table[data-testid=c015-outbreak] th { background: var(--chip, #F6F6F6); text-align: left; font-weight: 600; }
.imi-office main.imi-mgr table[data-testid=c015-outbreak] th, .imi-office main.imi-mgr table[data-testid=c015-outbreak] td { padding: 4px 6px !important; }
.imi-office main.imi-mgr p.imi-15-foot { font-size: 12px; color: var(--muted, #6D6D6D); }
.imi-15-acts { display: flex; flex-wrap: wrap; gap: 8px; padding: 12px 18px; border-top: 1px solid var(--hair, #ECECEC); background: var(--wash, #FAFAFA); }
.imi-office .imi-15-acts button { min-width: 104px; }
@media (max-width: 699px) {
  .imi-15-body { padding: 12px 12px 4px; }
  .imi-15-acts { padding: 12px; }
  .imi-office .imi-15-acts button { flex: 1 1 120px; }
  .imi-15-lines td:first-child { white-space: normal !important; }
  /* the answer lines take the rest of the width (their 220 px minimum squeezed the labels into broken words) */
  .imi-15-lines:not(.imi-15-notified) { width: 100%; }
  .imi-15-lines td[data-testid$="-value"] { min-width: 0 !important; width: 58%; }
  /* the two "notified" lines: label and answer, then time label and time, one pair under the other */
  .imi-15-notified tr { display: grid; grid-template-columns: minmax(0, 46%) minmax(0, 1fr); gap: 2px 8px; margin-bottom: 8px; }
  .imi-15-notified td { display: block; padding-left: 0 !important; }
  /* the outbreak table keeps its words whole and scrolls inside its own box */
  .imi-office main.imi-mgr table[data-testid=c015-outbreak] th, .imi-office main.imi-mgr table[data-testid=c015-outbreak] td { white-space: nowrap; overflow-wrap: normal; }
}
@media print {
  main.imi-mgr:has(> [data-testid=c015]) > *:not([data-testid=c015]) { display: none !important; }
  [data-testid=c015] .imi-15-acts { display: none !important; }
  .imi-15-body { padding: 0 !important; font-size: 12.5px; }
  .imi-15-lines td { padding-top: 1px; padding-bottom: 1px; }
  .imi-office main.imi-mgr section[data-testid=c015] .imi-15-body p.imi-15-sec { margin: 10px 0 2px; font-size: 13.5px; }
  .imi-office main.imi-mgr section[data-testid=c015] .imi-15-body > p { margin: 4px 0; }
  .imi-15-head { margin-bottom: 6px; }
  .imi-15-head td { padding-top: 0; padding-bottom: 0; }
  .imi-15-head tr:first-child td { font-size: 14.5px; padding-bottom: 4px; }
  .imi-office main.imi-mgr p.imi-15-note { border: 0; padding: 0; background: none; color: #000; }
  .imi-office main.imi-mgr table[data-testid=c015-outbreak] th { background: none; }
}
`;

function Line({ l, testid }) {
  return (
    <tr data-testid={testid}><td style={{ paddingRight: 8, whiteSpace: 'nowrap' }}>{l.label}:</td>
      <td style={{ ...LINE, minWidth: 220 }} data-testid={`${testid}-value`}>{l.value || ' '}</td></tr>
  );
}

export default function C015Print({ c, onClose }) {
  if (c.error) return <section data-testid="c015"><style>{F_CSS}</style><div className="imi-15-body"><p>The C015 could not be loaded ({c.error}).</p></div><div className="imi-15-acts"><button onClick={onClose}>Close</button></div></section>;
  return (
    <section data-testid="c015">
      <style>{F_CSS}</style>
      <div className="imi-15-body">
      <table data-testid="c015-header" className="imi-15-head"><tbody>
        <tr><td colSpan={2}><b>{c.title}</b></td></tr>
        <tr><td>Document No.:</td><td data-testid="c015-doc">{c.document_no}</td></tr>
        <tr><td>Revision No.:</td><td data-testid="c015-rev">{c.revision_no}</td></tr>
        <tr><td>Department:</td><td>{c.department}</td></tr>
        <tr><td>Issue Date:</td><td>{c.issue_date}</td></tr>
        <tr><td>Revision Date:</td><td>{c.revision_date}</td></tr>
      </tbody></table>
      <p className="imi-15-proc">Procedure: {c.procedure}</p>
      <p data-testid="c015-blank-note" className="imi-15-note">{c.blank_note}</p>
      <table className="imi-15-lines"><tbody>{c.top.map((l, i) => <Line key={i} l={l} testid={`c015-top-${i}`} />)}</tbody></table>
      {[c.reporter, c.owner].map((s, k) => (
        <div key={k}><p className="imi-15-sec"><b>{s.title}</b></p>
          <table className="imi-15-lines"><tbody>{s.lines.map((l, i) => <Line key={i} l={l} testid={`c015-${k ? 'owner' : 'reporter'}-${i}`} />)}</tbody></table></div>
      ))}
      <p className="imi-15-sec"><b>{c.outbreak.title}</b></p>
      <div className="imi-scroll"><table data-testid="c015-outbreak" style={{ borderCollapse: 'collapse' }}>
        <thead><tr>{c.outbreak.columns.map((h) => <th key={h} style={{ border: '1px solid #333', padding: 2 }}>{h}</th>)}</tr></thead>
        <tbody>{(c.outbreak.rows.length ? c.outbreak.rows : [c.outbreak.columns.map(() => '')]).map((r, i) => (
          <tr key={i}>{r.map((v, j) => <td key={j} style={{ border: '1px solid #333', padding: 2, minWidth: 40 }}>{v || ' '}</td>)}</tr>))}</tbody>
      </table></div>
      {c.outbreak.notes.length ? <p>{c.outbreak.notes.join(' ')}</p> : null}
      <p className="imi-15-sec"><b>{c.clinical.title}</b></p><p data-testid="c015-clinical" style={{ ...LINE, whiteSpace: 'pre-wrap' }}>{c.clinical.value || ' '}</p>
      <p className="imi-15-sec"><b>{c.action.title}</b> {c.action.hint}</p><p data-testid="c015-action" style={{ ...LINE, whiteSpace: 'pre-wrap' }}>{c.action.value || ' '}</p>
      <table className="imi-15-lines imi-15-notified"><tbody>{c.notified.map((n, i) => (
        <tr key={i} data-testid={`c015-notified-${i}`}><td>{n.label}:</td><td style={LINE}>{n.value || ' '}</td>
          <td style={{ paddingLeft: 8 }}>{n.time_label}:</td><td style={LINE}>{n.time || ' '}</td></tr>))}</tbody></table>
      <p data-testid="c015-signature">{c.signature.label}: ________________________________ {c.signature.date_label}: _______/_______/______</p>
      <p className="imi-15-foot">{c.footer}</p>
      </div>
      <div className="imi-15-acts"><button className="imi-primary" onClick={() => window.print()}>Print</button> <button onClick={onClose}>Close</button></div>
    </section>
  );
}
