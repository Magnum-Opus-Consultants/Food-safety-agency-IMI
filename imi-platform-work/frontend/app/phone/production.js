'use client';
// PRODUCTION on the web inspector page (build spec of 29 Nov 2026), screen by screen as Louis's design "IMI phone - three-part day
// (12 Nov 2026).html" (renderProduction, renderCounts, sbTab, detTab, issues(), prodLocked()): the same words, the same order, the same
// look (phone.css). Three sub-tabs: Counts / Stun and bleed / Detained / disease; "Production complete" lists the open issues first.
// Every capture is ONE `entry.set` {"item_key", "slot", "data"} through the existing outbox (data null removes a row); the vet's decision
// on a detained carcass is the EXISTING `vet.marked` (entered by the inspector for the vet). While "may NOT commence" stands, every capture
// is locked (the existing instruction); the vet's decision is not (R30: vet lines always flow in). The rules live in
// lib/phone/production.mjs (tested there); this file only shows them.
import { useEffect, useState } from 'react';
import * as P from '../../lib/phone/production.mjs';
import { LIMITS, clip, cutMessage, tooLong } from '../../lib/phone/limits.mjs';
import { BIG, Btn, Field, INSTR_TEXT, Refused, refusedOf } from './screens';

const RED = { color: 'var(--no)', fontWeight: 700 };
const GREEN = { color: 'var(--yes)', fontWeight: 700 };
const tid = (x) => String(x).split(' ')[0];

export function ProductionView({ day, g, act, hhmm, def, abattoir, form, vets, ui, setUi }) {
  // capture is read-only under "may NOT commence" (the instruction) and once the day is submitted (End of day; as the app)
  const locked = !!g.prodLocked || !!g.closed;
  const [drafts, setDrafts] = useState({ heads: {} });
  const [showIssues, setShowIssues] = useState(false);
  const [busy, setBusy] = useState(false);
  const head = (<>
    <Btn testid="back-home" className="ph-back" onClick={() => act.go('home')}>← The three parts</Btn>
    <Btn testid="raise-nc" className="ph-nc" onClick={() => act.openNc('production')}>Raise non-conformance</Btn>
    <h2 className="ph-h2">Production</h2>
    {g.closed ? <p data-testid="prod-closed" className="ph-ok">This day is submitted. Shown read-only. A correction goes through the regional manager.</p> : null}
    {g.prodLocked ? (
      <div data-testid="prod-instruction" className="ph-instr">
        <div data-testid="prod-instr-text" className="ph-instr-h">{INSTR_TEXT}</div>
        <div>Decision of {g.latest ? hhmm(g.latest.at) : ''}. {g.latest && g.latest.reasons ? `Reasons: ${g.latest.reasons}` : ''}</div>
        <div>Recording the slaughter is locked. Still open: Raise non-conformance, releasing a line, recording the resolution and the decision again.</div>
      </div>
    ) : !g.latest ? <p data-testid="prod-nodecision" className="ph-warnbox">No morning decision is recorded yet. Slaughter may only commence after the decision in the Morning part.</p>
      : g.stale ? <p data-testid="prod-stale" style={BIG.red}>The morning inspection was changed after the decision. Record the decision again in the Morning part.</p> : null}
  </>);
  if (!def) {
    return (
      <section data-testid="production" className="ph-screen">
        {head}
        <p data-testid="prod-def-missing" className="ph-warnbox">The production list (species, conditions, limits) is not on this phone yet. It is fetched as soon as there is signal.</p>
      </section>
    );
  }
  const tier = P.tierOf(abattoir);
  const lines = P.linesOf(abattoir);
  const vals = P.shownValues(day.prod);
  const psec = ui.psec || 'counts';
  const sbDone = P.rowsOf(vals, P.K.stun).length > 0 && P.rowsOf(vals, P.K.bleed).length > 0;
  const list = P.issues({ def, tier, lines, vals, drafts, extra: ui.extra || {} });
  const det = P.rowsOf(vals, P.K.detained);
  const sdet = P.serverDetentions(day.server);
  const open = det.filter((r) => !decisionOf(day, sdet, r)).length;
  const done = P.isComplete(vals);
  const doneAt = P.completedAt(day);
  const tabs = [['counts', 'Counts', false], ['sb', 'Stun and bleed', sbDone], ['det', 'Detained / disease', false]];
  const common = { def, tier, lines, vals, day, act, ui, setUi, locked, hhmm };
  async function complete() {
    if (busy) return;
    if (list.length) { setShowIssues(true); return; }
    setBusy(true);
    try {
      const m = await act.setProd(P.K.complete, 1, P.completeData(true));
      if (m) { setShowIssues(false); act.go('home'); }
    } finally { setBusy(false); }
  }
  return (
    <section data-testid="production" className="ph-screen">
      {head}
      <div data-testid="p-tabs" className="ph-steps">
        {/* the chosen tab carries the tick (QA P3 17, as the Morning's); a tab done (design: stun and bleed both sampled) is ticked when not chosen */}
        {tabs.map(([k, l, ok]) => <Btn key={k} testid={`psec-${k}`} on={psec === k} onClick={() => setUi((u) => ({ ...u, psec: k }))}>{ok && psec !== k ? '✓ ' : ''}{l}</Btn>)}
      </div>
      <div data-testid="prodbody" className={locked ? 'ph-prodlock' : undefined}>
        {psec === 'counts' ? <CountsTab {...common} drafts={drafts} setDrafts={setDrafts} />
          : psec === 'sb' ? <StunBleedTab {...common} />
            : <DetainedTab {...common} form={form} vets={vets} sdet={sdet} g={g} />}
      </div>
      {showIssues && list.length ? <div data-testid="issues" className="ph-alert">Before you go on:<ul>{list.map((x, i) => <li key={i} data-testid="issue-line">{x}</li>)}</ul></div> : null}
      {open ? <p data-testid="det-note" className="ph-note">{open} carcass{open > 1 ? 'es are' : ' is'} still waiting for the vet. That does not block the rest of the record.</p> : null}
      {done ? (
        <div data-testid="prod-done-card" className="ph-ok">
          Production completed{doneAt ? ` at ${hhmm(doneAt)}` : ''}.
          <Btn testid="prod-undo" className="ph-wide" disabled={locked || busy} onClick={() => act.setProd(P.K.complete, 1, P.completeData(false))}>Production is not complete after all (undo)</Btn>
        </div>
      ) : <Btn testid="prod-done" className="ph-primary" disabled={locked || busy} onClick={complete}>Production complete</Btn>}
      <Refused day={day} k={P.keyOf(P.K.complete, 1)} />
    </section>
  );
}

// ---------------- Counts (design renderCounts) ----------------
function CountsTab({ def, tier, lines, vals, day, act, ui, setUi, locked, drafts, setDrafts }) {
  const cur = lines.find((l) => l.line_no === ui.line) || lines[0];
  const n = cur.line_no;
  const extra = (ui.extra || {})[n] || [];
  const sps = P.lineSpecies(def, cur, vals, extra);
  const sel = sps.includes((ui.sel || {})[n]) ? ui.sel[n] : sps[0];
  const others = P.speciesCodes(def).filter((x) => !sps.includes(x));
  const setSel = (x) => setUi((u) => ({ ...u, sel: { ...(u.sel || {}), [n]: x } }));
  const dk = `${n}|${sel}`;
  const dr = drafts[dk] || { c: { cond: '', n: '' }, o: { item: '', cond: '', n: '' } };
  const setDr = (next) => setDrafts((d) => ({ ...d, [dk]: next }));
  const othersRec = lines.filter((l) => l.line_no !== n && P.lineEvidence(def, tier, l, vals, drafts, (ui.extra || {})[l.line_no]).has);
  const unitWord = tier === 'medium' ? 'This shift on this line' : 'This line';
  return (
    <div data-testid="counts">
      <p className="ph-sub"><b data-testid="counts-sched">{P.SCHED_NAME[P.groupOf(def)] || P.SCHED_NAME.red_meat}</b> · {P.TIER_NAME[tier]} tier · kept separately per line{tier === 'medium' ? ', shift' : ''} and species</p>
      {lines.length < 2 ? <div className="ph-k" data-testid="one-line" style={{ marginBottom: 8 }}>Line: <b>{cur.name}</b></div> : (<>
        <div className="ph-lbl">Which slaughter line?</div>
        <div className="ph-pick" data-testid="line-picker">
          {lines.map((l) => <Btn key={l.line_no} testid={`line-${l.line_no}`} on={l.line_no === n} disabled={locked} onClick={() => setUi((u) => ({ ...u, line: l.line_no }))}>{l.name}</Btn>)}
        </div>
      </>)}
      <div className="ph-card" data-testid="slaughtered">
        <b>{tier === 'low' ? 'Slaughtered today' : 'Slaughtered this shift'} · {cur.name}</b>
        <div className="ph-small">Head per species; units are worked out per species and in total.</div>
        {sps.map((x) => {
          const k = P.keyOf(P.K.count, P.countSlot(n, P.speciesIndex(def, x)));
          const row = P.headRow(vals, def, n, x);
          return (
            <div key={x}>
              <div className="ph-nrow">
                <span>{P.speciesLabel(def, x)}{P.unitHint(def, x) ? <span className="ph-small"> ({P.unitHint(def, x)})</span> : null}</span>
                <WholeBox testid={`head-${tid(x)}`} label={`${P.speciesLabel(def, x)}: head slaughtered`} saved={row ? String(row.head) : ''} disabled={locked}
                  onBad={(v) => setDrafts((d) => ({ ...d, heads: { ...(d.heads || {}), [`${n}|${x}`]: v } }))}
                  onSave={(v) => {
                    const r = P.countData(n, x, v);
                    if (r.err) return r.err;
                    setDrafts((d) => { const h = { ...(d.heads || {}) }; delete h[`${n}|${x}`]; return { ...d, heads: h }; });
                    act.setProd(P.K.count, P.countSlot(n, P.speciesIndex(def, x)), r.data);
                    return null;
                  }} />
              </div>
              <Refused day={day} k={k} />
            </div>
          );
        })}
        {others.length ? (<>
          <div className="ph-lbl">+ Add another species on this line</div>
          <Picker id="sp-add" options={others} placeholder="Search species…" value="" disabled={locked}
            onPick={(x) => { setUi((u) => ({ ...u, extra: { ...(u.extra || {}), [n]: [...((u.extra || {})[n] || []), x] }, sel: { ...(u.sel || {}), [n]: x } })); }} />
        </>) : null}
      </div>
      {sel ? (<>
        <div className="ph-lbl">Condemnations for (one species at a time; ● = has entries)</div>
        <div className="ph-pick" data-testid="sp-chips">
          {sps.map((x) => (
            <Btn key={x} testid={`chip-${tid(x)}`} on={sel === x} onClick={() => setSel(x)}>
              {P.spName(def, x)}{P.speciesHasEntries(def, vals, n, x, drafts) ? <span data-testid={`dot-${tid(x)}`} style={{ color: 'var(--brand)' }}> ●</span> : null}
            </Btn>
          ))}
        </div>
        <CarcassCard def={def} vals={vals} day={day} act={act} line={n} sp={sel} dr={dr} setDr={setDr} locked={locked} />
        <OffalCard def={def} vals={vals} day={day} act={act} line={n} sp={sel} dr={dr} setDr={setDr} locked={locked} />
      </>) : <p className="ph-note" data-testid="no-species">No species is set for this line. Add the species slaughtered on it above.</p>}
      {tier === 'low' ? <PmCard def={def} vals={vals} day={day} act={act} line={n} locked={locked} />
        : <ChecksCard def={def} tier={tier} vals={vals} day={day} act={act} line={cur} locked={locked} />}
      <div className="ph-live" data-testid="live">
        {unitWord}: {P.countText(def, vals, n, sps)} · carcasses condemned {P.fmtNum(sps.reduce((a, x) => a + P.carcassCount(vals, n, x), 0))} · offal {P.fmtNum(sps.reduce((a, x) => a + P.offalCount(vals, n, x), 0))}
        {sel ? <div className="ph-small" data-testid="live-species">{P.spName(def, sel)}: slaughtered {P.oneCount(def, P.headOf(vals, def, n, sel), sel)} · carcasses {P.fmtNum(P.carcassCount(vals, n, sel))} · offal {P.fmtNum(P.offalCount(vals, n, sel))}</div> : null}
      </div>
      {othersRec.length ? <div className="ph-small" data-testid="also-recorded">Also recorded today: {othersRec.map((l) => l.name).join(', ')}</div> : null}
    </div>
  );
}

// A whole-number box (design numField): keeps its own draft, saves on leaving the box; a number that is not valid is NOT saved and the
// box says so ("Whole number, 0 or more"). onSave returns an error sentence or null.
function WholeBox({ testid, label, saved, onSave, onBad, disabled }) {
  const [v, setV] = useState(saved || '');
  const [err, setErr] = useState('');
  useEffect(() => { setV(saved || ''); setErr(''); }, [saved]);
  const blur = () => {
    if ((v || '') === (saved || '')) { setErr(''); if (onBad) onBad(''); return; }
    const e = onSave(v);
    if (e) { setErr(e); if (onBad) onBad(v); } else setErr('');
  };
  return (
    <span className="ph-nf">
      <input type="text" inputMode="numeric" autoComplete="off" aria-label={label} data-testid={testid} className={err ? 'is-bad' : undefined} value={v} placeholder="0"
        disabled={disabled} onChange={(e) => setV(e.target.value)} onBlur={blur} />
      {err ? <span data-testid={`${testid}-err`} style={{ ...RED, fontSize: 13 }}>{err}</span> : null}
    </span>
  );
}

// The searchable pick-list (design picker(): type to filter, tap to pick; long lists stay closed until typing or "All n").
function Picker({ id, options, placeholder, value, onPick, onChange, disabled }) {
  const [q, setQ] = useState('');
  const [all, setAll] = useState(false);
  if (value) {
    return (
      <div className="ph-pk-val" data-testid={`${id}-value`}>
        <span>{value}</span>
        <Btn testid={`${id}-change`} disabled={disabled} onClick={() => { onChange(''); setQ(''); setAll(true); }}>Change</Btn>
      </div>
    );
  }
  const m = P.pickMatches(options, q, all);
  return (<>
    <div className="ph-pk-row">
      <input type="search" data-testid={`${id}-search`} value={q} placeholder={placeholder} aria-label={placeholder} autoComplete="off" enterKeyHint="done" disabled={disabled}
        onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); const f = P.pickMatches(options, q, true).shown[0]; if (f) { onPick(f); setQ(''); setAll(false); } } }} />
      {options.length > 3 ? (all
        ? <Btn testid={`${id}-hide`} className="ph-pk-btn" onClick={() => setAll(false)}>Hide</Btn>
        : <Btn testid={`${id}-all`} className="ph-pk-btn" aria-label={`Show all ${options.length}`} disabled={disabled} onClick={() => setAll(true)}>All {options.length}</Btn>) : null}
    </div>
    <div className="ph-pk-list" data-testid={`${id}-list`} role="listbox">
      {m.none ? <span className="ph-small" data-testid={`${id}-none`}>No match for &quot;{q.trim()}&quot;. Check the spelling or clear the search.</span> : null}
      {m.shown.map((x) => <Btn key={x} testid={`${id}-pick-${x}`} disabled={disabled} onClick={() => { onPick(x); setQ(''); setAll(false); }}>{x}</Btn>)}
      {m.more > 0 ? <span className="ph-small">{m.more} more: keep typing</span> : null}
    </div>
  </>);
}

// A typed number of a draft (number of carcasses, how many): shows the design's "Whole number, 0 or more" while it is not valid.
function DraftNum({ testid, label, value, onChange, disabled }) {
  const bad = P.parseWhole(value).err;
  return (
    <span className="ph-nf">
      <input type="text" inputMode="numeric" autoComplete="off" aria-label={label} data-testid={testid} className={bad ? 'is-bad' : undefined} value={value} placeholder="0"
        disabled={disabled} onChange={(e) => onChange(e.target.value)} />
      {bad ? <span data-testid={`${testid}-err`} style={{ ...RED, fontSize: 13 }}>{P.WHOLE_BAD}</span> : null}
    </span>
  );
}

function CarcassCard({ def, vals, day, act, line, sp, dr, setDr, locked }) {
  const conds = P.conditionsOf(def);
  const rows = P.carcassRows(vals, line, sp);
  const none = P.noneRow(vals, P.K.carcass, line, sp);
  const triggers = P.triggersOf(def);
  const ready = !P.carcassData(line, sp, dr.c.cond, dr.c.n, conds).err;
  const started = P.cStarted(dr);
  async function add() {
    const r = P.carcassData(line, sp, dr.c.cond, dr.c.n, conds);
    if (r.err) return;
    const slot = P.nextFreeSlot(day.prod, P.K.carcass);
    if (slot === null) return;
    const m = await act.setProd(P.K.carcass, slot, r.data);
    if (!m) return;
    setDr({ ...dr, c: { cond: '', n: '' } });
    if (none) await act.setProd(P.K.carcass, none.slot, null);       // the design: a real entry takes "No carcasses condemned today" away
  }
  return (
    <div className="ph-card" data-testid="carcass">
      <b>Whole carcasses condemned · {P.spName(def, sp)}</b>
      {rows.map((x) => (
        <div key={x.slot}>
          <div className="ph-item" data-testid="carcass-item">
            <span>{P.fmtNum(x.data.number)} × {x.data.condition}{triggers.includes(x.data.condition) ? <b data-testid="carcass-alert" style={{ ...RED, display: 'block' }}>NOTIFIABLE DISEASE: the regional managers and the IMI manager are alerted.</b> : null}</span>
            <Btn testid={`carcass-del-${x.slot}`} className="ph-mini" disabled={locked} onClick={() => act.setProd(P.K.carcass, x.slot, null)}>Remove</Btn>
          </div>
          <Refused day={day} k={x.k} />
        </div>
      ))}
      {rows.length ? null : (<>
        <div className="ph-small">None yet.</div>
        <Btn testid="no-carc" className={`ph-mini${none ? ' ph-sel-yes' : ''}`} disabled={locked}
          onClick={() => (none ? act.setProd(P.K.carcass, none.slot, null) : act.setProd(P.K.carcass, P.nextFreeSlot(day.prod, P.K.carcass), P.noneData(line, sp)))}>
          {none ? 'No carcasses condemned today: recorded (tap to undo)' : 'No carcasses condemned today'}
        </Btn>
        {none ? <Refused day={day} k={none.k} /> : null}
      </>)}
      <div className="ph-lbl">Condition ({P.conditionsSource(def)})</div>
      <Picker id="carc-cond" options={conds} placeholder="Type to search, e.g. cyst" value={dr.c.cond} disabled={locked}
        onPick={(v) => setDr({ ...dr, c: { ...dr.c, cond: v } })} onChange={(v) => setDr({ ...dr, c: { ...dr.c, cond: v } })} />
      <div className="ph-nrow"><span>Number of carcasses</span><DraftNum testid="carc-n" label="Number of carcasses" value={dr.c.n} disabled={locked} onChange={(v) => setDr({ ...dr, c: { ...dr.c, n: v } })} /></div>
      <div className="ph-row">
        <Btn testid="carc-add" className="ph-mid" style={{ flex: 1 }} disabled={locked || !ready} onClick={add}>Add carcasses</Btn>
        {started ? <Btn testid="carc-clear" className="ph-mini" disabled={locked} onClick={() => setDr({ ...dr, c: { cond: '', n: '' } })}>Clear</Btn> : null}
      </div>
    </div>
  );
}

function OffalCard({ def, vals, day, act, line, sp, dr, setDr, locked }) {
  const conds = P.conditionsOf(def);
  const items = P.offalItemsOf(def);
  const rows = P.offalRows(vals, line, sp);
  const none = P.noneRow(vals, P.K.offal, line, sp);
  const ready = !P.offalData(line, sp, dr.o.item, dr.o.cond, dr.o.n, items, conds).err;
  const started = P.oStarted(dr);
  async function add() {
    const r = P.offalData(line, sp, dr.o.item, dr.o.cond, dr.o.n, items, conds);
    if (r.err) return;
    const slot = P.nextFreeSlot(day.prod, P.K.offal);
    if (slot === null) return;
    const m = await act.setProd(P.K.offal, slot, r.data);
    if (!m) return;
    setDr({ ...dr, o: { item: '', cond: '', n: '' } });
    if (none) await act.setProd(P.K.offal, none.slot, null);
  }
  return (
    <div className="ph-card" data-testid="offal">
      <b>Offal condemned · {P.spName(def, sp)}</b>
      {rows.map((x) => (
        <div key={x.slot}>
          <div className="ph-item" data-testid="offal-item">
            <span>{P.fmtNum(x.data.number)} × {x.data.item} · {x.data.condition}</span>
            <Btn testid={`offal-del-${x.slot}`} className="ph-mini" disabled={locked} onClick={() => act.setProd(P.K.offal, x.slot, null)}>Remove</Btn>
          </div>
          <Refused day={day} k={x.k} />
        </div>
      ))}
      {rows.length ? null : (<>
        <div className="ph-small">None yet.</div>
        <Btn testid="no-off" className={`ph-mini${none ? ' ph-sel-yes' : ''}`} disabled={locked}
          onClick={() => (none ? act.setProd(P.K.offal, none.slot, null) : act.setProd(P.K.offal, P.nextFreeSlot(day.prod, P.K.offal), P.noneData(line, sp)))}>
          {none ? 'No offal condemned today: recorded (tap to undo)' : 'No offal condemned today'}
        </Btn>
        {none ? <Refused day={day} k={none.k} /> : null}
      </>)}
      <div className="ph-lbl">Offal item (Schedule 8 offal columns)</div>
      <Picker id="off-item" options={items} placeholder="Search offal item…" value={dr.o.item} disabled={locked}
        onPick={(v) => setDr({ ...dr, o: { ...dr.o, item: v } })} onChange={(v) => setDr({ ...dr, o: { ...dr.o, item: v } })} />
      <div className="ph-lbl">Condition (same list as carcasses)</div>
      <Picker id="off-cond" options={conds} placeholder="Type to search, e.g. cyst" value={dr.o.cond} disabled={locked}
        onPick={(v) => setDr({ ...dr, o: { ...dr.o, cond: v } })} onChange={(v) => setDr({ ...dr, o: { ...dr.o, cond: v } })} />
      <div className="ph-nrow"><span>How many</span><DraftNum testid="off-n" label="How many" value={dr.o.n} disabled={locked} onChange={(v) => setDr({ ...dr, o: { ...dr.o, n: v } })} /></div>
      <div className="ph-row">
        <Btn testid="off-add" className="ph-mid" style={{ flex: 1 }} disabled={locked || !ready} onClick={add}>Add offal</Btn>
        {started ? <Btn testid="off-clear" className="ph-mini" disabled={locked} onClick={() => setDr({ ...dr, o: { item: '', cond: '', n: '' } })}>Clear</Btn> : null}
      </div>
    </div>
  );
}

// Low tier: the post-mortem question (scope decision 1). Medium and high: the scheduled checks of the definition.
function PmCard({ def, vals, day, act, line, locked }) {
  const a = P.pmAnswer(vals, line);
  return (
    <div className="ph-card ph-q" data-testid="pm-done">
      <p style={{ margin: '0 0 6px' }}>{P.pmQuestion(def)}</p>
      <span className="ph-yn">
        <Btn testid="pm-done-yes" className="ph-yes" on={a === 'yes'} disabled={locked} onClick={() => act.setProd(P.K.pm, line, P.pmData(line, 'yes'))}>Yes</Btn>
        <Btn testid="pm-done-no" className="ph-no" on={a === 'no'} disabled={locked} onClick={() => act.setProd(P.K.pm, line, P.pmData(line, 'no'))}>No</Btn>
      </span>
      <Refused day={day} k={P.keyOf(P.K.pm, line)} />
    </div>
  );
}

function ChecksCard({ def, tier, vals, day, act, line, locked }) {
  const checks = P.checksOf(def, tier);
  return (
    <div className="ph-card" data-testid="checks">
      <b>{tier === 'medium' ? 'Checks · twice a shift' : 'Scheduled checks · one tap each'} · {line.name}</b>
      {checks.map((c) => <CheckRow key={c.id} c={c} vals={vals} day={day} act={act} line={line.line_no} locked={locked} shift={tier === 'medium' ? day.shift : null} />)}
      <div className="ph-small">Not-due checks remind you later. You can still answer them now.</div>
    </div>
  );
}

function CheckRow({ c, vals, day, act, line, locked, shift }) {
  const a = P.checkAnswer(vals, line, c);
  const saved = a && a.value !== null && a.value !== undefined ? P.fmtT(a.value) : '';
  const [v, setV] = useState(saved);
  const [err, setErr] = useState('');
  useEffect(() => { setV(saved); }, [saved]);
  const slot = P.checkSlot(line, c.index);
  const send = (ok, raw) => {
    const r = P.checkData(line, c.id, ok, raw);
    if (r.err) { setErr(r.err); return; }
    setErr('');
    act.setProd(P.K.check, slot, r.data);
  };
  return (
    <div className="ph-check" data-testid={`check-${c.id}`}>
      <div className="ph-check-t"><b>{c.name}</b><span className="ph-small">{shift ? `${shift} · ${c.when}` : c.when}</span></div>
      {c.unit ? <input type="text" inputMode="decimal" autoComplete="off" aria-label={`${c.name}: reading`} data-testid={`check-val-${c.id}`} placeholder={c.unit} value={v} disabled={locked}
        onChange={(e) => setV(clip(e.target.value, LIMITS.value))}
        onBlur={() => { if (v === saved) return; const p = P.parseDec(v); if (p.err) { setErr(p.err === 'too_many_decimals' ? P.PREC_BAD : 'Not a number'); return; } if (a && a.ok) send(a.ok, v); else setErr(v.trim() ? 'Tap OK or Not OK to record it' : ''); }} /> : null}
      <span className="ph-yn">
        <Btn testid={`check-${c.id}-yes`} className="ph-yes" on={!!a && a.ok === 'yes'} disabled={locked} onClick={() => send('yes', v)}>OK</Btn>
        <Btn testid={`check-${c.id}-no`} className="ph-no" on={!!a && a.ok === 'no'} disabled={locked} onClick={() => send('no', v)}>Not OK</Btn>
      </span>
      {err ? <span data-testid={`check-err-${c.id}`} style={{ ...RED, fontSize: 13, flex: '1 1 100%' }}>{err}</span> : null}
      <div style={{ flex: '1 1 100%' }}><Refused day={day} k={P.keyOf(P.K.check, slot)} /></div>
    </div>
  );
}

// ---------------- Stun and bleed (design sbTab) ----------------
function StunBleedTab({ def, lines, vals, day, act, ui, setUi, locked }) {
  const today = P.daySpecies(def, lines, vals);
  const sel = today.includes(ui.sbSel) ? ui.sbSel : today[0];
  const bsel = today.includes(ui.blSel) ? ui.blSel : today[0];
  const sw = ui.sw || { run: false, t0: 0, el: null };
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!sw.run) return undefined;
    const id = setInterval(() => setTick((x) => x + 1), 100);
    return () => clearInterval(id);
  }, [sw.run]);
  const [typed, setTyped] = useState('');
  const [btyped, setBtyped] = useState('');
  const lim = P.stunMax(def);
  const unit = P.bleedUnit(def);
  const red = P.groupOf(def) === 'red_meat';
  const tr = sw.el !== null && sw.el !== undefined ? null : P.stunTypedResult(def, typed);
  const sbValue = sw.el !== null && sw.el !== undefined ? sw.el : tr && tr.value > 0 && tr.value <= P.STUN_SECONDS_MAX ? tr.value : null;
  const br = P.bleedTypedResult(def, bsel, btyped);
  const bValue = br && br.value > 0 && br.value <= P.BLEED_VALUE_MAX ? br.value : null;
  const setSw = (next) => setUi((u) => ({ ...u, sw: next }));
  const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
  const chips = (kind, cur, set) => (today.length > 1
    ? <div className="ph-pick">{today.map((x) => <Btn key={x} testid={`${kind}-${tid(x)}`} on={cur === x} onClick={() => set(x)}>{P.spName(def, x)}</Btn>)}</div>
    : <div className="ph-small">{P.spName(def, cur)}</div>);
  const stun = P.rowsOf(vals, P.K.stun);
  const bleeds = P.rowsOf(vals, P.K.bleed);
  async function addStun() {
    if (sbValue === null) return;
    const source = sw.el !== null && sw.el !== undefined ? 'timer' : 'typed';
    const r = P.stunData(sel, sbValue, source);
    if (r.err) return;
    const slot = P.nextFreeSlot(day.prod, P.K.stun);
    if (slot === null) return;
    const m = await act.setProd(P.K.stun, slot, r.data);
    if (m) { setSw({ run: false, t0: 0, el: null }); setTyped(''); }
  }
  async function addBleed() {
    if (bValue === null) return;
    const r = P.bleedData(bsel, bValue, unit);
    if (r.err) return;
    const slot = P.nextFreeSlot(day.prod, P.K.bleed);
    if (slot === null) return;
    const m = await act.setProd(P.K.bleed, slot, r.data);
    if (m) setBtyped('');
  }
  return (<>
    <div className="ph-card" data-testid="sb-card">
      <b>Stun-to-bleed time (a timed sample)</b>
      <div className="ph-small">From the stun to the bleeding cut: {lim} seconds at most ({P.stunRegulation(def)}).</div>
      {chips('sbsel', sel, (x) => setUi((u) => ({ ...u, sbSel: x })))}
      <div className="ph-swtime" data-testid="sw-time" aria-live="off">{sw.run ? P.fmtSec((now() - sw.t0) / 1000) : sw.el !== null && sw.el !== undefined ? P.fmtSec(sw.el) : '0,0 s'}</div>
      <div className="ph-row">
        {sw.run
          ? <Btn testid="sw-stop" big style={{ flex: 1 }} disabled={locked} onClick={() => setSw({ run: false, t0: 0, el: P.ceil2((now() - sw.t0) / 1000) })}>Stop</Btn>
          : <Btn testid="sw-start" big style={{ flex: 1 }} disabled={locked} onClick={() => setSw({ run: true, t0: now(), el: null })}>Start the timer</Btn>}
        {sw.el !== null && sw.el !== undefined ? <Btn testid="sw-clear" className="ph-mini" onClick={() => setSw({ run: false, t0: 0, el: null })}>Clear</Btn> : null}
      </div>
      {sw.el !== null && sw.el !== undefined ? <div data-testid="sw-res" style={P.stunOver(def, sw.el) ? RED : GREEN}>{P.fmtSec(sw.el)}: {P.stunOver(def, sw.el) ? `OVER the limit of ${lim} s` : `within ${lim} s`}</div> : null}
      <div className="ph-lbl">Or type the seconds (timed by hand)</div>
      <div className="ph-small" data-testid="prec-note-sb">{P.PREC_NOTE} The stopwatch time is rounded UP to 0,01 s.</div>
      <div className="ph-row" style={{ flexWrap: 'wrap' }}>
        <input type="text" inputMode="decimal" autoComplete="off" aria-label="Stun-to-bleed: seconds typed" data-testid="sb-typed" value={typed} placeholder="seconds" style={{ maxWidth: 130 }}
          disabled={locked || (sw.el !== null && sw.el !== undefined) || sw.run} onChange={(e) => setTyped(clip(e.target.value, LIMITS.value))} />
        {tr ? <span data-testid="sb-typed-res" style={tr.bad ? RED : tr.ok ? GREEN : undefined}>{tr.text}</span> : null}
      </div>
      <Btn testid="sb-add" className="ph-mid ph-wide" disabled={locked || sbValue === null || sw.run} onClick={addStun}>Add this sample</Btn>
      <div data-testid="sb-list">
        {stun.length ? stun.map((r, i) => (
          <div key={r.slot}>
            <div className="ph-item" data-testid="sb-item">
              <span>{P.spName(def, r.data.species)} · {P.fmtSec(r.data.seconds)} · {P.stunOver(def, r.data.seconds) ? <b style={RED} data-testid="sb-over">OVER the limit of {lim} s</b> : <b style={GREEN}>OK</b>}</span>
              <span className="ph-item-acts">
                {P.stunOver(def, r.data.seconds) ? <Btn testid={`sb-nc-${i}`} className="ph-mini ph-nc" onClick={() => act.openNc('production', P.stunNcPrefill(def, r.data.species, r.data.seconds))}>Raise non-conformance</Btn> : null}
                <Btn testid={`sb-del-${r.slot}`} className="ph-mini" disabled={locked} onClick={() => act.setProd(P.K.stun, r.slot, null)}>Remove</Btn>
              </span>
            </div>
            <Refused day={day} k={r.k} />
          </div>
        )) : <div className="ph-small">No samples yet.</div>}
      </div>
    </div>
    <div className="ph-card" data-testid="bleed-card">
      <b>Bleeding time (a sample)</b>
      {red ? (<>
        <div className="ph-extra" data-testid="bleed-tbc">{P.bleedNote(def)}</div>
        <div className="ph-small" style={{ marginTop: 4 }}>{P.bleedNoLimitNote(def)}</div>
      </>) : <div className="ph-extra" data-testid="bleed-tbc">{P.bleedNote(def)}</div>}
      {chips('blsel', bsel, (x) => setUi((u) => ({ ...u, blSel: x })))}
      <div className="ph-lbl">Bleeding time in {unit}</div>
      <div className="ph-small" data-testid="prec-note-bleed">{P.PREC_NOTE}</div>
      <div className="ph-row" style={{ flexWrap: 'wrap' }}>
        <input type="text" inputMode="decimal" autoComplete="off" aria-label={`Bleeding time in ${unit}`} data-testid="bleed-typed" value={btyped} placeholder={unit} style={{ maxWidth: 130 }}
          disabled={locked} onChange={(e) => setBtyped(clip(e.target.value, LIMITS.value))} />
        {br ? <span data-testid="bleed-typed-res" style={br.bad ? RED : br.ok ? GREEN : undefined}>{br.text}</span> : null}
      </div>
      <Btn testid="bleed-add" className="ph-mid ph-wide" disabled={locked || bValue === null} onClick={addBleed}>Add this sample</Btn>
      <div data-testid="bleed-list">
        {bleeds.length ? bleeds.map((r, i) => {
          const blim = P.bleedMin(def, r.data.species);
          const flag = P.bleedFlag(def, r.data.species, r.data.value);
          return (
            <div key={r.slot}>
              <div className="ph-item" data-testid="bleed-item">
                <span>{P.spName(def, r.data.species)} · {P.fmtT(r.data.value)} {r.data.unit || unit} · {blim === null ? 'no limit set' : flag ? <b style={RED} data-testid="bleed-flag">BELOW {blim} {unit}: flagged</b> : <b style={GREEN}>OK</b>}</span>
                <span className="ph-item-acts">
                  {flag ? <Btn testid={`bleed-nc-${i}`} className="ph-mini ph-nc" onClick={() => act.openNc('production', P.bleedNcPrefill(def, r.data.species, r.data.value))}>Raise non-conformance</Btn> : null}
                  <Btn testid={`bleed-del-${r.slot}`} className="ph-mini" disabled={locked} onClick={() => act.setProd(P.K.bleed, r.slot, null)}>Remove</Btn>
                </span>
              </div>
              <Refused day={day} k={r.k} />
            </div>
          );
        }) : <div className="ph-small">No samples yet.</div>}
      </div>
    </div>
    <p className="ph-note">{P.samplingNote(def)}</p>
  </>);
}

// ---------------- Detained / disease (design detTab) ----------------
const decisionOf = (day, sdet, row) => P.vetDecisionOf(day, row.slot, sdet);

function DetainedTab({ def, lines, vals, day, act, locked, hhmm, form, vets, sdet, g, ui, setUi }) {
  const today = P.daySpecies(def, lines, vals);
  const sp = today.includes(ui.detSp) ? ui.detSp : today[0];
  const [no, setNo] = useState('');
  const [reason, setReason] = useState('');
  const [cut, setCut] = useState('');
  const det = P.rowsOf(vals, P.K.detained);
  const open = det.filter((r) => !decisionOf(day, sdet, r)).length;
  const typeNo = (x) => { if (tooLong(x, LIMITS.carcassNo)) { setNo(clip(x, LIMITS.carcassNo)); setCut(cutMessage('Carcass number', LIMITS.carcassNo)); } else { setNo(x); setCut(''); } };
  const typeReason = (x) => { if (tooLong(x, LIMITS.detainReason)) { setReason(clip(x, LIMITS.detainReason)); setCut(cutMessage('Reason for detaining', LIMITS.detainReason)); } else { setReason(x); setCut(''); } };
  async function add() {
    const r = P.detainedData(no, sp, reason);
    if (r.err) return;
    const slot = P.nextFreeSlot(day.prod, P.K.detained);
    if (slot === null) return;
    const m = await act.setProd(P.K.detained, slot, r.data);
    if (m) { setNo(''); setReason(''); }
  }
  return (<>
    <div className="ph-card" data-testid="det-card">
      <b>Detained for the vet</b>
      <div className="ph-small">{P.detainedNote(def)}</div>
      <div className="ph-lbl">Carcass number</div>
      <input type="text" autoComplete="off" aria-label="Carcass number" data-testid="det-no" style={BIG.input} value={no} placeholder="e.g. 112" disabled={locked} onChange={(e) => typeNo(e.target.value)} />
      {today.length > 1 ? (<>
        <div className="ph-lbl">Species</div>
        <div className="ph-pick">{today.map((x) => <Btn key={x} testid={`detsp-${tid(x)}`} on={sp === x} disabled={locked} onClick={() => setUi((u) => ({ ...u, detSp: x }))}>{P.spName(def, x)}</Btn>)}</div>
      </>) : null}
      <div className="ph-lbl">Reason for detaining</div>
      <input type="text" autoComplete="off" aria-label="Reason for detaining" data-testid="det-reason" style={BIG.input} value={reason} placeholder="e.g. lesions in the liver, for the vet" disabled={locked} onChange={(e) => typeReason(e.target.value)} />
      {cut ? <span data-testid="det-cut" style={{ ...RED, display: 'block' }}>{cut}</span> : null}
      <Btn testid="det-add" className="ph-mid ph-wide" disabled={locked || !no.trim() || !reason.trim()} onClick={add}>Add to the detained list</Btn>
    </div>
    <div className="ph-card" data-testid="det-list">
      <b>Detained list</b> <span className={`ph-badge${open ? ' b-medium' : ''}`} data-testid="det-open">{open} open</span>
      {det.length ? det.map((r) => <DetainedRow key={r.slot} r={r} def={def} day={day} sdet={sdet} act={act} hhmm={hhmm} vets={vets} g={g} />) : <div className="ph-small">Nothing detained.</div>}
    </div>
    <ProdNotifiable def={def} vals={vals} day={day} act={act} form={form} locked={locked} />
    <p className="ph-note" data-testid="trigger-note">{P.triggerNote(def)}</p>
  </>);
}

function DetainedRow({ r, def, day, sdet, act, hhmm, vets, g }) {
  const dec = decisionOf(day, sdet, r);
  const s = sdet[r.slot];
  const refused = (day.vetMarks || []).filter((x) => x.slot === r.slot).pop();
  const at = (s && s.detained_at) || (day.prodAt && day.prodAt[r.k]) || null;
  const [o, setO] = useState({ outcome: null, portion: '', vetId: vets.length === 1 ? vets[0].vet_id : null, paperSigned: null });
  const [busy, setBusy] = useState(false);
  const entryId = s && s.entry_id ? s.entry_id : null;
  const msgId = day.prodMsg && day.prodMsg[r.k] ? day.prodMsg[r.k] : null;
  const canName = !!(entryId || msgId);
  const ready = P.vetMarkedReady(o) && canName;
  async function record() {
    if (!ready || busy) return;
    setBusy(true);
    try {
      const vet = vets.find((v) => v.vet_id === o.vetId);
      const payload = P.vetMarkedPayload({ detentionEntryId: entryId, detentionMessageId: msgId, vetId: o.vetId, outcome: o.outcome, portion: o.portion, paperSigned: o.paperSigned });
      const m = await act.vetMarked(payload, { slot: r.slot, outcome: o.outcome, vet_name: vet ? vet.display_name : '' });
      if (m) setO({ outcome: null, portion: '', vetId: o.vetId, paperSigned: null });
    } finally { setBusy(false); }
  }
  return (
    <div className="ph-card" data-testid="det-item" style={{ marginTop: 6 }}>
      <div className="ph-row"><b>Carcass {r.data.carcass_no} · {P.spName(def, r.data.species)}</b><span className={`ph-badge${dec ? '' : ' b-medium'}`} data-testid="det-status">{dec ? dec.word : 'Waiting for the vet'}</span></div>
      <div className="ph-small">{r.data.reason}{at ? ` · detained ${hhmm(at)}` : ''}</div>
      <Refused day={day} k={r.k} />
      {dec ? (
        <div className="ph-small" data-testid="det-decided">
          Vet&apos;s decision: <b>{dec.word}</b>{dec.at ? ` on ${String(dec.at).slice(0, 10)}` : ''}{dec.mark ? ` (${dec.mark})` : ''}
          {dec.local && g.waitingToSend(dec.message_id) ? ' - not yet received by FSA' : ''}
          {dec.awaiting ? <span data-testid="det-awaiting"> · waiting for the vet&apos;s own confirmation</span> : null}
        </div>
      ) : (<>
        {refused && refused.refused ? <p data-testid="det-vet-refused" role="alert" style={{ ...BIG.red, fontWeight: 700, margin: '4px 0' }}>NOT ACCEPTED: the vet&apos;s decision ({P.vetOutcomeWord(refused.outcome)}) was not recorded. Record it again.</p> : null}
        <div className="ph-lbl">Vet&apos;s decision</div>
        <div className="ph-pick">{P.VET_OUTCOMES.map(([k, w]) => <Btn key={k} testid={`detdec-${r.slot}-${tid(w)}`} on={o.outcome === k} onClick={() => setO({ ...o, outcome: k })}>{w}</Btn>)}</div>
        {o.outcome === 'partially_condemned' ? (
          <Field label="Which portion was condemned"><input data-testid={`det-portion-${r.slot}`} style={BIG.input} value={o.portion} onChange={(e) => setO({ ...o, portion: clip(e.target.value, LIMITS.vetPortion) })} /></Field>
        ) : null}
        <div className="ph-lbl">Vet</div>
        {vets.length ? <div className="ph-pick">{vets.map((v) => <Btn key={v.vet_id} testid={`det-vet-${r.slot}-${v.vet_id}`} on={o.vetId === v.vet_id} onClick={() => setO({ ...o, vetId: v.vet_id })}>{v.display_name}</Btn>)}</div>
          : <p className="ph-warnbox" data-testid={`det-novet-${r.slot}`}>No vet is listed for this abattoir on this phone. Ask the regional manager to add the vet; open this page again with signal.</p>}
        <div className="ph-lbl">Did the vet sign the paper certificate?</div>
        <span className="ph-yn">
          <Btn testid={`det-paper-${r.slot}-yes`} className="ph-yes" on={o.paperSigned === true} onClick={() => setO({ ...o, paperSigned: true })}>Yes</Btn>
          <Btn testid={`det-paper-${r.slot}-no`} className="ph-no" on={o.paperSigned === false} onClick={() => setO({ ...o, paperSigned: false })}>No</Btn>
        </span>
        <div className="ph-small">Entered by the inspector for the vet, and marked so. The decision is time-stamped when it is recorded.</div>
        {!canName ? <p className="ph-small" data-testid={`det-wait-${r.slot}`}>This carcass was detained on another phone: its vet&apos;s decision can be recorded once FSA has received it (open this page with signal).</p> : null}
        <Btn testid={`det-record-${r.slot}`} className="ph-mid ph-wide" disabled={!ready || busy} onClick={record}>Record the vet&apos;s decision</Btn>
      </>)}
    </div>
  );
}

// The production notifiable question (design notifQuestion("prod", ...)): an alert that is raised stays raised; suspected may become
// confirmed. The disease names are the Morning form's own list (the official list, picked from the menu).
function ProdNotifiable({ def, vals, day, act, form, locked }) {
  const nv = P.notifiableOf(vals) || {};
  const status = nv.status || null;
  const notif = form && Array.isArray(form.items) ? form.items.find((i) => i.kind === 'notifiable') : null;
  const names = notif && Array.isArray(notif.disease_list) ? notif.disease_list : P.triggersOf(def);
  const [other, setOther] = useState('');
  const opts = status === 'suspected' ? [['suspected', 'Suspected'], ['confirmed', 'Confirmed']] : status === 'confirmed' ? [['confirmed', 'Confirmed']]
    : [['none', 'No notifiable disease'], ['suspected', 'Suspected'], ['confirmed', 'Confirmed']];
  const set = (st, disease) => act.setProd(P.K.notifiable, 1, P.notifiableData(st, disease));
  const raised = status === 'suspected' || status === 'confirmed';
  return (
    <div className="ph-card" data-testid="notif-card-prod">
      <b>{P.notifQuestion(def)}</b>
      <div className="ph-pick">{opts.map(([v, l]) => <Btn key={v} testid={`notif-prod-${v}`} on={status === v} disabled={locked} onClick={() => set(v, v === 'none' ? '' : nv.disease || '')}>{l}</Btn>)}</div>
      {raised ? (<>
        <div className="ph-lbl">Which disease?</div>
        {notif && notif.disease_list_note ? <p className="ph-small">The names below are {notif.disease_list_note}.</p> : null}
        <div className="ph-pick">{names.filter((x) => x !== 'Other').map((x) => <Btn key={x} testid={`notifname-prod-${tid(x)}`} on={nv.disease === x} disabled={locked} onClick={() => set(status, x)}>{x}</Btn>)}</div>
        {names.includes('Other') ? <>
          <Field label="Other disease"><input data-testid="notif-prod-other" style={BIG.input} value={other} disabled={locked} placeholder="Other: type the name" onChange={(e) => setOther(clip(e.target.value, LIMITS.disease))} /></Field>
          <Btn testid="notif-prod-other-go" disabled={locked || !other.trim()} onClick={() => set(status, other.trim())}>Use this name</Btn>
        </> : null}
        {refusedOf(day, P.keyOf(P.K.notifiable, 1)) ? null
          : <p data-testid="notif-alert-prod" style={BIG.red}>NOTIFIABLE DISEASE: {status === 'confirmed' ? 'Confirmed' : 'Suspected'} {nv.disease || '(name it)'}. The regional managers and the IMI manager are alerted on the office website.</p>}
        <div className="ph-small">An alert that has been raised stays raised: an e-mail cannot be called back. A suspected case can be upgraded to confirmed.</div>
      </>) : null}
      <Refused day={day} k={P.keyOf(P.K.notifiable, 1)} />
    </div>
  );
}
