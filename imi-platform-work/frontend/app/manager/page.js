'use client';
// Item 10: the regional manager page, read-only parts. Today's mornings in scope, open alerts with "I have seen this",
// one record's ledger. Items 13 and 14 add the settle and approve buttons. Refreshes by asking every 30 seconds.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ensureCsrf, hhmm } from '../../lib/web-api';
import ManagerExtras from './extras';
import Cars from './cars';
import SiteSettings from './sitesettings';
import C015Print from './c015';
import VetChecks from './vetchecks';
import VetDetentions from './vetdetentions';
import Reports from './reports';
import { managerProduction } from '../../lib/phone/production.mjs';
import './office.css';

// QA P3 16 (14 Nov 2026): usable at phone width: no sideways page scroll (the table scrolls inside its own box, long words wrap), and
// every button and box at least 44 px high. Only this page's own elements are styled.
// Veritas look (27 Nov 2026, office.css): on a computer the buttons and boxes are 40 px (as the desktop Veritas); at phone width every
// button and box stays at least 44 px high (and the buttons 44 px wide), as QA P3 16 asks.
const PHONE_CSS = `
.imi-mgr button, .imi-mgr input, .imi-mgr select { box-sizing: border-box; max-width: 100%; }
.imi-mgr { overflow-wrap: anywhere; max-width: 100%; }
.imi-mgr .imi-scroll { overflow-x: auto; max-width: 100%; }
@media (max-width: 699px) {
  .imi-office .imi-mgr button, .imi-office .imi-mgr select, .imi-office .imi-mgr input:not([type=checkbox]):not([type=radio]),
  .imi-office .imi-mgr input[type=checkbox], .imi-office .imi-mgr input[type=radio], .imi-office .imi-top button { min-height: 44px; font-size: 16px; }
  .imi-office .imi-mgr button, .imi-office .imi-top button { min-width: 44px; }
}
`;

// The person's roles in words (under the name in the head of the page).
const ROLE_WORDS = { inspector: 'Inspector', veterinarian: 'Vet', arm: 'Assistant regional manager', rm: 'Regional manager', ho: 'Head office', imi_manager: 'IMI manager' };
function roleWords(roles) { return (roles || []).map((r) => ROLE_WORDS[r] || r).join(' · '); }
// Louis's look (28 Nov 2026, his website mock-up): the small kicker line above the title, on the page, the loading screen and the sign-in.
const KICKER = 'Food Safety Agency · IMI Manager';
const TITLE = 'Independent Meat Inspection (IMI)';

// The tabs' words: the part's own heading without its bracket ("Alerts (last 7 days)" is the tab "Alerts"); a few long headings get a
// shorter tab. The whole heading is the tab's tooltip.
const SHORT = {
  'Changes waiting for you to settle': 'Changes to settle',
  'Readings needed per abattoir': 'Readings needed',
};
const ICON = {
  phone: 'M8 2.5h8A1.5 1.5 0 0 1 17.5 4v16a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 20V4A1.5 1.5 0 0 1 8 2.5zM10.5 18.5h3',
  download: 'M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14',
  office: 'M4 4.5h16v15H4zM9 4.5v15M12 9h5M12 13h5',   // the office website (two panes)
};
function Svg({ d, size = 22 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
}

// Louis's look (28 Nov 2026): the parts of the page as a row of TABS under the title, in place of the sidebar. The tabs are made from the
// page's own headings (each part adds its heading when the person may see it, so a new part, e.g. Reports, gets its tab by itself). A tab
// scrolls to its part; the tab of the part in view is underlined. The row stays at the top while the page scrolls; on a phone it scrolls
// sideways inside its own bar (never the page), and the underlined tab is kept in view.
function TabNav({ mainRef }) {
  const [items, setItems] = useState([]);
  const [active, setActive] = useState(null);
  const barRef = useRef(null);
  useEffect(() => {
    const main = mainRef.current;
    if (!main) return undefined;
    const scan = () => {
      const used = new Set();
      const next = Array.from(main.querySelectorAll('h2')).map((h, i) => {
        const t = (h.textContent || '').replace(/\s+/g, ' ').trim();
        if (!h.id) h.id = `imi-sec-${t.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40)}${document.querySelectorAll(`[id^="imi-sec-"]`).length ? `-${i}` : ''}`;
        if (used.has(h.id)) h.id = `${h.id}-${i}`;
        used.add(h.id);
        const m = t.match(/^(.*?)\s*\((.*)\)\s*$/);
        const label = /^Ledger /.test(t) ? 'Ledger' : m ? m[1] : t;
        return { id: h.id, label: SHORT[label] || label, full: t };
      });
      setItems((old) => (JSON.stringify(old) === JSON.stringify(next) ? old : next));
    };
    scan();
    const mo = new MutationObserver(scan);
    mo.observe(main, { childList: true, subtree: true, characterData: true });
    return () => mo.disconnect();
  }, [mainRef]);
  useEffect(() => {
    const on = () => {
      let cur = items.length ? items[0].id : null;
      const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
      for (const it of items) { const el = document.getElementById(it.id); if (el && el.getBoundingClientRect().top <= 140) cur = it.id; }
      if (atEnd && items.length && window.scrollY > 0) cur = items[items.length - 1].id;
      setActive(cur);
    };
    on();
    window.addEventListener('scroll', on, { passive: true });
    return () => window.removeEventListener('scroll', on);
  }, [items]);
  // the underlined tab is kept inside the row's view (on a phone the row is wider than the screen)
  useEffect(() => {
    const bar = barRef.current;
    const tab = bar && active ? bar.querySelector(`[data-for="${active}"]`) : null;
    if (!tab || bar.scrollWidth <= bar.clientWidth) return;
    const left = Math.max(0, tab.offsetLeft - (bar.clientWidth - tab.offsetWidth) / 2);
    if (bar.scrollTo) bar.scrollTo({ left, behavior: 'smooth' }); else bar.scrollLeft = left;
  }, [active]);
  function go(id) {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setActive(id);
  }
  return (
    <nav className="imi-tabs" aria-label="Parts of this page">
      <div className="imi-tabs-in" ref={barRef}>
        {items.map((it) => (
          <button key={it.id} type="button" className="imi-tab" data-for={it.id} aria-current={active === it.id} onClick={() => go(it.id)} title={it.full}>{it.label}</button>
        ))}
      </div>
    </nav>
  );
}

const STATE_TEXT = {
  not_started: 'Not started',
  in_progress: 'In progress',
  decided_may: 'Slaughter MAY commence',
  decided_not: 'Slaughter may NOT commence',
  out_of_date: 'OUT OF DATE: decision must be recorded again',
};

// Production (build spec 29 Nov 2026): the day's Production part as the inspector's day screen names it (Not started / In progress /
// Done / Locked) with the day's totals, from the server's day list (lib/phone/production.mjs managerProduction). The ledger lines of
// Production come in the server's own words (backend/ledger/words.py), shown as they are below.
const PROD_PILL = { not_started: '', in_progress: 'st-in_progress', done: 'st-decided_may', locked: 'st-decided_not' };
function ProductionCell({ r }) {
  const p = managerProduction(r);
  if (!p) return <td data-label="Production" data-testid="production">-</td>;
  return (
    <td data-label="Production" data-testid="production">
      <span className={`imi-pill ${PROD_PILL[p.state]}`} data-testid="production-state">{p.word}</span>
      {p.state === 'done' && p.completedAt ? <span data-testid="production-done-at"> at {hhmm(p.completedAt)}</span> : null}
      {p.totals ? <div data-testid="production-totals">{p.totals}</div> : null}
      {p.bySpecies ? <div data-testid="production-species">{p.bySpecies}</div> : null}
      {p.detainedOpen ? <div data-testid="production-detained">{p.detainedOpen} detained, waiting for the vet</div> : null}
      {p.notifiable ? <div data-testid="production-notifiable" style={{ color: 'var(--no)', fontWeight: 600 }}>Notifiable disease raised in Production</div> : null}
      {p.flags.length ? <div data-testid="production-flags" style={{ color: 'var(--no)' }}><b>Flagged:</b> {p.flags.join('; ')}</div>
        : p.flagsCount ? <div data-testid="production-flags" style={{ color: 'var(--no)' }}><b>Flagged:</b> {p.flagsCount} (over or under a limit, or more condemned than slaughtered)</div> : null}
      {p.issues.length ? <div data-testid="production-issues"><b>Still open:</b> {p.issues.join(' ')}{p.issuesCount > p.issues.length ? ` (and ${p.issuesCount - p.issues.length} more)` : ''}</div> : null}
    </td>
  );
}

// UI item 1 (18 Nov 2026; Louis signed in as an inspector on this office page and found "nothing there"): a person whose only work is on
// the phone (the inspector's 'sync.morning') and who holds NONE of this page's permissions ('record.read' for the manager lists and the
// CAR register, 'vet.nc_check' for the vet's part) is told in plain words to use the phone page. A person who is ALSO a manager or a vet
// holds one of those and keeps this page exactly as before. Front end only: the server's rules are unchanged.
function phoneOnlyPerson(me) {
  const p = (me && me.permissions) || [];
  return p.includes('sync.morning') && !p.includes('record.read') && !p.includes('vet.nc_check') && !p.includes('vet.confirm') && !p.includes('vet.decide');
}

// Sign-in in Louis's look (28 Nov 2026; before: the Veritas photo and scrim): the kicker and the title on the light page, a clean white
// card. A failed sign-in still shows the "Login" box (the person's own wish). The plain answer of the server stays in login-msg (read
// out by a screen reader; the browser tests read it there).
const LOGIN_BAD = 'Login Particulars Entered is Not Correct';
function SignIn({ onDone }) {
  const [name, setName] = useState('');
  const [pw, setPw] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [popup, setPopup] = useState('');
  const nameRef = useRef(null);
  const okRef = useRef(null);
  useEffect(() => { if (nameRef.current) nameRef.current.focus(); }, []);
  useEffect(() => { if (popup && okRef.current) okRef.current.focus(); }, [popup]);
  async function go(e) {
    e.preventDefault();
    if (busy) return;
    if (!name.trim() || !pw) { const t = 'Type your login name and your password.'; setMsg(t); setPopup(t); return; }
    setBusy(true);
    setMsg('Signing in...');
    let r;
    try { r = await api('auth/login', { method: 'POST', body: { login_name: name, password: pw, client: 'web' } }); } catch { r = { status: 0, data: {} }; }
    setPw('');
    setBusy(false);
    if (r.status === 200) { await ensureCsrf(); onDone(r.data); return; }
    const text = r.data.detail || `Sign-in refused (${r.status}).`;
    setMsg(text);
    setPopup(r.status === 0 ? 'The server could not be reached. Check the internet connection and try again.'
      : [400, 401, 403].includes(r.status) && !/too many|wait|minutes/i.test(text) ? LOGIN_BAD : text);
  }
  function closePopup() { setPopup(''); if (nameRef.current) nameRef.current.focus(); }
  return (
    <main className="imi-signin imi-signin-main">
      <div className="imi-signin-wrap">
        <p className="imi-signin-kicker">{KICKER}</p>
        <h1 className="imi-signin-title">{TITLE}</h1>
        <form onSubmit={go} data-testid="signin" className="imi-signin-card" noValidate>
          <h2 className="imi-signin-h">Sign in</h2>
          <label>Login name<input ref={nameRef} data-testid="login-name" value={name} onChange={(e) => { setName(e.target.value); setPopup(''); }} autoComplete="username" /></label>
          <label>Password<input data-testid="login-password" type="password" value={pw} onChange={(e) => { setPw(e.target.value); setPopup(''); }} autoComplete="current-password" /></label>
          <button data-testid="login-go" type="submit" className="imi-primary" disabled={busy}>{busy ? 'Signing in...' : 'Sign in'}</button>
          <p data-testid="login-msg" className="imi-sr" role="status">{msg}</p>
          <p className="imi-signin-help">For regional managers, vets and head office. Inspectors use the IMI Inspector app.</p>
        </form>
      </div>
      {popup ? (
        <div className="imi-modal-scrim" onMouseDown={(e) => { if (e.target === e.currentTarget) closePopup(); }}
          onKeyDown={(e) => {
            if (e.key === 'Escape') closePopup();
            else if (e.key === 'Tab') { e.preventDefault(); if (okRef.current) okRef.current.focus(); }   // focus stays in the box (OK is its one button)
          }}>
          <div className="imi-modal" role="alertdialog" aria-modal="true" aria-labelledby="imi-login-title" aria-describedby="imi-login-text" data-testid="login-popup">
            <h3 id="imi-login-title">Login</h3>
            <p id="imi-login-text">{popup}</p>
            <div className="imi-modal-acts"><button ref={okRef} type="button" data-testid="login-popup-ok" onClick={closePopup}>OK</button></div>
          </div>
        </div>
      ) : null}
    </main>
  );
}

export default function Manager() {
  const [me, setMe] = useState(null);
  const [checked, setChecked] = useState(false);
  const [today, setToday] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [ledger, setLedger] = useState(null);
  const [c015, setC015] = useState(null);             // A3b: the C015 print of one day
  const [note, setNote] = useState('');
  const [tick, setTick] = useState(0);
  const [tickAuto, setTickAuto] = useState(false);     // was the last refresh the page's own timer (not a person)? (D6)
  const [out, setOut] = useState(null);                 // QA defect 4: null, 'busy' (signing out) or 'failed'
  // Codex round 1, finding 2: everything on this page that belongs to ONE person (the lists, the open ledger with its inspection details and
  // correction history, the note) is cleared when the sign-in is lost and before another person's is accepted; an answer that arrives
  // for a request made under an earlier sign-in is thrown away. `epoch` counts the sign-ins this page has had.
  const epoch = useRef(0);
  // Louis's look (28 Nov 2026): the parts of the page are tabs under the title (TabNav, made from the headings in `main`); the Veritas
  // sidebar, its slim rail and the phone drawer behind the menu button are gone.
  const mainRef = useRef(null);
  // 28 Nov 2026: the Android app is downloaded only by a signed-in person (nginx asks the server before serving /download/app). A visitor
  // sent here by the download link or QR code arrives with ?download=1 and, once signed in, sees the download card at the top.
  const [wantDownload, setWantDownload] = useState(false);
  useEffect(() => {
    try { setWantDownload(new URLSearchParams(window.location.search).has('download')); } catch { setWantDownload(false); }
  }, []);
  useEffect(() => { document.title = 'IMI Manager'; }, []);
  const clearPerson = useCallback(() => { setToday(null); setAlerts(null); setLedger(null); setC015(null); setNote(''); setTick(0); setTickAuto(false); }, []);
  const outRef = useRef(null); outRef.current = out;
  const lose = useCallback(() => { epoch.current += 1; setOut(null); setMe(null); clearPerson(); }, [clearPerson]);
  const accept = useCallback((person) => { epoch.current += 1; clearPerson(); setOut(null); setMe(person); }, [clearPerson]);

  useEffect(() => {
    api('auth/me').then((r) => { if (r.status === 200) setMe(r.data); setChecked(true); });
  }, []);

  const refresh = useCallback(async (auto = false) => {
    if (outRef.current) return;                      // signing out (or it failed): nothing is fetched for the screen
    const e = epoch.current;
    const [t, a] = await Promise.all([api('manager/today', { auto }), api('manager/alerts', { auto })]);
    if (e !== epoch.current) return;                 // asked under an earlier sign-in: not this person's answer
    if (t.status === 401 || a.status === 401) { lose(); return; }
    setToday(t.status === 200 ? t.data : { error: t.status });
    setAlerts(a.status === 200 ? a.data : { error: a.status });
    setTickAuto(auto);
    setTick((x) => x + 1);
  }, [lose]);

  useEffect(() => {
    if (!me || phoneOnlyPerson(me)) return undefined;   // UI item 1: an inspector's office page asks the server for no manager list
    refresh();
    const id = setInterval(() => refresh(true), 30000);     // the page's own timer: marked, so it is not counted as activity (D6)
    return () => clearInterval(id);
  }, [me, refresh]);

  async function ack(id) {
    const e = epoch.current;
    const r = await api(`manager/alerts/${id}/ack`, { method: 'POST' });
    if (e !== epoch.current) return;
    if (r.status === 401) { lose(); return; }
    setNote(r.status === 200 ? 'Recorded: you have seen this alert.' : `Not recorded (${r.status}).`);
    refresh();
  }
  async function openC015(id) {
    const e = epoch.current;
    const r = await api(`records/${id}/c015`);
    if (e !== epoch.current) return;
    if (r.status === 401) { lose(); return; }
    setC015(r.status === 200 ? r.data : { error: r.status });
  }
  async function openLedger(id) {
    const e = epoch.current;
    const r = await api(`records/${id}/ledger`);
    if (e !== epoch.current) return;                 // the person who asked is no longer signed in on this page
    if (r.status === 401) { lose(); return; }
    setLedger(r.status === 200 ? r.data : { error: r.status });
  }
  // QA defect 4 (14 Nov 2026): the signed-out form is shown only after the SERVER has signed the person out. Before, the form came at once
  // and a sign-out call that never arrived left the manager signed in (on a shared office computer the next person was in as that manager).
  // The person's lists are cleared at once (nothing still on its way may reach the screen); "Signing out..." shows until the server
  // answers; if it cannot be reached the page says signing out FAILED and offers to try again.
  async function signOut() {
    epoch.current += 1; clearPerson();               // first: nothing that is still on its way may reach the screen after this
    setOut('busy'); outRef.current = 'busy';
    let r;
    try { r = await api('auth/logout', { method: 'POST' }); } catch { r = { status: 0 }; }
    if (r.status !== 200 && r.status !== 401) {      // not sure: ask the server whether this browser is still signed in
      try { const m = await api('auth/me'); if (m.status === 401) r = { status: 401 }; } catch { /* no answer: still not sure */ }
    }
    if (r.status === 200 || r.status === 401) { setOut(null); lose(); } else setOut('failed');
  }

  // Veritas shell: the ledger and the C015 open at the end of the page, so they are brought into view when they open
  useEffect(() => {
    if (!ledger && !c015) return;
    const el = document.querySelector(c015 ? '[data-testid=c015]' : '[data-testid=ledger]');
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [ledger && ledger.record_date, ledger && ledger.shift, ledger && ledger.abattoir_code, !!c015]);   // eslint-disable-line react-hooks/exhaustive-deps

  // A14: a vet (no manager lists) sees only the vet's part of this page
  const vetOnly = !!me && ['vet.nc_check', 'vet.confirm', 'vet.decide'].some((x) => me.permissions.includes(x)) && !me.permissions.includes('record.read');
  if (!checked) {
    return (
      <div className="imi-office"><style>{PHONE_CSS}</style>
        <main className="imi-loading"><p className="imi-signin-kicker">{KICKER}</p><p className="imi-signin-title">{TITLE}</p><div className="imi-spin" /><span>Loading...</span></main>
      </div>
    );
  }
  // ONE sign-in page (Ethan, 30 Nov 2026: "make sure there is only one login page"): not signed in (or just signed out) here means the
  // office website's sign-in, which brings the person back to this page afterwards (?next=manager); the app download keeps its ?download=1.
  if (!me) {
    if (typeof window !== 'undefined') window.location.replace(wantDownload ? '/office?download=1' : '/office?next=manager');
    return (
      <div className="imi-office"><style>{PHONE_CSS}</style>
        <main className="imi-loading"><p className="imi-signin-kicker">{KICKER}</p><p className="imi-signin-title">{TITLE}</p><div className="imi-spin" /><span>Taking you to the sign-in...</span></main>
      </div>
    );
  }
  const today_words = new Date().toLocaleDateString('en-ZA', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Africa/Johannesburg' });
  // A page without sections (the inspector's message, signing out) has no tabs: nothing to go to.
  const noNav = !!out || phoneOnlyPerson(me);
  return (
    <div className="imi-office" data-nav={noNav ? 'none' : 'sections'}>
      <style>{PHONE_CSS}</style>
      {/* Louis's head: the kicker and the title at the left; the app download, who is signed in and Sign out at the right */}
      <header className="imi-top">
        <a className="imi-brand" href="/manager"><small>{KICKER}</small><b>{TITLE}</b></a>
        {out ? null : (
          <div className="imi-top-acts">
            {/* to the office website (Louis's design) and back (Ethan, 30 Nov 2026: "so that we can navigate between them") */}
            <a className="imi-side-dl imi-to-office" href="/office" data-testid="to-office" title="Open the office website">
              <Svg d={ICON.office} size={20} /><span className="imi-dl-words">Office website</span>
            </a>
            <a className="imi-side-dl" href="/download/app" data-testid="side-download" title="Download the IMI Inspector app for Android">
              <Svg d={ICON.download} size={20} /><span className="imi-dl-words">Download the app</span>
            </a>
            <div className="imi-who" data-testid="who">
              <b title={`Signed in as ${me.display_name}`}>{me.display_name}</b><span>{roleWords(me.roles)}</span>
            </div>
            <button type="button" data-testid="signout" onClick={signOut}>Sign out</button>
          </div>
        )}
      </header>
      <div className="imi-frame">
        <TabNav mainRef={mainRef} />
        <div className="imi-content">
    <main className="imi-mgr" ref={mainRef}>
      <div className="imi-hello"><h1>Welcome, {me.display_name}</h1><p>{today_words}</p></div>
      {!out && (wantDownload || phoneOnlyPerson(me)) ? (
        <section className="imi-dl-card" data-testid="download-app">
          <span className="imi-dl-ico" aria-hidden="true"><Svg d={ICON.download} size={26} /></span>
          <div className="imi-dl-text">
            <b>IMI Inspector app for Android</b>
            <span>Open this page on the phone or tablet, tap the button, then Download anyway, Open and Install. After signing in to the app you choose your own PIN.</span>
          </div>
          <a className="imi-dl-btn" href="/download/app" data-testid="download-app-go">Download the app</a>
        </section>
      ) : null}
      <p data-testid="dev-banner">Development: invented data only. Nothing is sent to anyone.</p>
      {out ? (
        <section data-testid="signout-state">
          <p>Signed in as {me.display_name}.</p>
          {out === 'busy' ? <p data-testid="signing-out" role="status">Signing out... (waiting for the server)</p> : (
            <div data-testid="signout-failed" role="alert" className="imi-bad-box">
              <b>Signing out FAILED: you may still be signed in.</b> The server could not be reached. Try again; if it keeps failing, close every window of this browser before you leave the computer.
              <p><button data-testid="signout-retry" onClick={signOut} style={{ minHeight: 44 }}>Try to sign out again</button></p>
            </div>
          )}
        </section>
      ) : (
        <>
          {phoneOnlyPerson(me) ? (
            <section data-testid="phone-only" className="imi-info-box">
              <span className="imi-info-ico" aria-hidden="true"><Svg d={ICON.phone} size={26} /></span>
              <p>You are signed in as an inspector. Your work is in the IMI Inspector app, or on the inspector page in this browser.</p>
              <p style={{ margin: 0 }}>This office website is for regional managers, vets and head office. The morning form, raising a CAR and your own CARs are in the IMI Inspector app on your phone or tablet. At a computer, use the inspector page: it does the same in the browser. Sign in there with the same login name and password.</p>
              {/* 28 Nov 2026: the web inspector page (/phone) is switched on for inspectors at a computer. -2 / -1 = the text column (one column on a phone). */}
              <p style={{ margin: '14px 0 0', gridColumn: '-2 / -1' }}>
                <a href="/phone" data-testid="phone-only-link" className="imi-primary" style={{ display: 'inline-flex', alignItems: 'center', minHeight: 44, padding: '0 16px', borderRadius: 10, border: '1.5px solid var(--teal)', fontSize: 14, fontWeight: 600, textDecoration: 'none' }}>Open the inspector page</a>
              </p>
            </section>
          ) : <>
          <p data-testid="note" role="status">{note}</p>

          <VetDetentions me={me} tick={tick} auto={tickAuto} setNote={setNote} />

          <VetChecks me={me} tick={tick} auto={tickAuto} setNote={setNote} />

          {vetOnly ? null : <>
          <h2>Today's mornings</h2>
          {today && today.records ? (
            today.records.length === 0 ? <p data-testid="today-empty">No mornings in your area today.</p> : (
              <div className="imi-scroll"><table data-testid="today" style={{ borderCollapse: 'collapse' }}>
                <thead><tr><th>Abattoir</th><th>Shift</th><th>Morning</th><th>Production</th><th>Decided</th><th>Criticals open</th><th>Findings</th><th>Form v2</th><th></th></tr></thead>
                <tbody>
                  {today.records.map((r) => (
                    <tr key={r.record_id} data-testid={`row-${r.record_id}`} style={{ borderTop: '1px solid #ECECEC' }}>
                      <td data-label="Abattoir">{r.abattoir_code}</td>
                      <td data-label="Shift">{r.shift}</td>
                      <td data-label="Morning" data-testid="state" style={{ color: r.instruction_active || r.out_of_date ? 'var(--no)' : 'inherit', fontWeight: r.instruction_active ? 700 : 400 }}>
                        <span className={`imi-pill st-${r.instruction_active || r.out_of_date ? 'decided_not' : r.morning_state}`}>{r.closed ? 'Closed. ' : ''}{STATE_TEXT[r.morning_state] || r.morning_state}</span>
                        {r.needs_resolution ? ' (no resolution yet)' : ''}
                        {r.redecision_allowed ? <span data-testid="redecision-note"> The inspector may record the decision ONE more time and sign again.</span> : null}
                        {r.resign_due ? <span data-testid="redecision-note"> Decision recorded again; waiting for the new signature.</span> : null}
                        {r.signed_again ? <span data-testid="redecision-note"> Decision recorded again and signed again.</span> : null}
                        {r.closed && r.out_of_date && !r.redecision_allowed ? <span data-testid="redecision-note"> The one more decision is already used: no further decision can be recorded.</span> : null}
                        {r.stops_after_close && r.stops_after_close.length ? (
                          <div data-testid="stops-after-close" style={{ border: '1px solid #EC343C', padding: '2px 6px', marginTop: 4 }}>
                            {r.stops_after_close.map((s) => (
                              <div key={s.decision_id} data-testid="stop-after-close">
                                <b>Stop after the close</b> ({s.decided_by}, {hhmm(s.decided_at)}): {s.reasons}.{' '}
                                {s.resolution ? <span data-testid="stop-after-close-resolved">Resolved by {s.resolution.resolved_by} at {hhmm(s.resolution.resolved_at)}. Action taken: {s.resolution.text}</span> : <b style={{ color: 'var(--no)' }}>Not resolved yet.</b>}
                                {s.flags.length ? <span data-testid="stop-after-close-flag" style={{ background: 'var(--warn-soft)', marginLeft: 4 }}> Check: {s.flags.join('; ')}.</span> : null}
                              </div>
                            ))}
                          </div>
                        ) : null}
                        {r.report_mail ? <div data-testid="report-mail" style={{ color: r.report_mail.startsWith('report not sent') ? 'var(--warn)' : 'inherit' }}>{r.report_mail}</div> : null}
                        {r.late_count ? <div data-testid="late-flag" style={{ background: 'var(--warn-soft)', border: '1px solid #E8C88A', padding: '2px 6px', display: 'inline-block', marginTop: 4 }}><b>LATE ({r.late_count}):</b> entered more than 24 hours before it arrived (longest {r.late_max_hours} hours).</div> : null}
                      </td>
                      <ProductionCell r={r} />
                      <td data-label="Decided">{r.decision ? `${r.decision.decided_by}, ${hhmm(r.decision.decided_at)}` : '-'}</td>
                      <td data-label="Criticals open">{r.open_holds ? `${r.open_holds} open` : '-'}</td>
                      <td data-label="Findings" data-testid="findings">
                        {r.findings_count ? (
                          <span data-testid="findings-flag" style={{ background: 'var(--warn-soft)', border: '1px solid #E8C88A', padding: '2px 6px', display: 'inline-block' }}>
                            <b>FINDING ({r.findings_count}):</b> {r.findings.join('; ')}. Not a stop: the inspector decides.
                          </span>
                        ) : '-'}
                      </td>
                      <td data-label="Form v2" data-testid="v2-col">
                        {r.form_version_no ? <span>v{r.form_version_no}. </span> : null}
                        {r.hints && r.hints.length ? <span data-testid="hints-flag" style={{ background: 'var(--warn-soft)', border: '1px solid #E8C88A', padding: '2px 6px', display: 'inline-block' }}><b>McAuley&apos;s list:</b> {r.hints.join('; ')}. A hint, never a block: the inspector decides.</span> : null}
                        {r.ca_open ? <span data-testid="ca-open-flag" style={{ display: 'inline-block', marginLeft: 4 }}><b>Corrective action open ({r.ca_open})</b></span> : null}
                        {r.deviations && r.deviations.length ? <span data-testid="deviation-flag" style={{ display: 'inline-block', marginLeft: 4, color: 'var(--no)' }}><b>DEVIATION from the abattoir&apos;s own number:</b> {r.deviations.join('; ')}. FSA decides on the inspection frequency; the system changes nothing.</span> : null}
                        {r.older_number_flags && r.older_number_flags.length ? <span data-testid="older-number-flag" style={{ display: 'inline-block', marginLeft: 4, background: 'var(--warn-soft)' }}><b>Older site number kept:</b> {r.older_number_flags.join('; ')}.</span> : null}
                        {r.state_vet_pending ? <span data-testid="state-vet-flag" style={{ display: 'inline-block', marginLeft: 4, color: 'var(--no)' }}><b>State vet not yet notified</b></span> : null}
                        {r.disease_raised ? <button data-testid={`c015-open-${r.record_id}`} onClick={() => openC015(r.record_id)} style={{ marginLeft: 4 }}>Notifiable Disease Report (C015)</button> : null}
                      </td>
                      <td data-label="" className="imi-row-act">{me.permissions.includes('ledger.read') ? <button data-testid={`ledger-${r.record_id}`} onClick={() => openLedger(r.record_id)}>Ledger</button> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            )
          ) : <p>{today && today.error ? `Could not load (${today.error}).` : 'Loading...'}</p>}

          <h2>Alerts (last 7 days)</h2>
          {alerts && alerts.alerts ? (
            alerts.alerts.length === 0 ? <p data-testid="alerts-empty">No alerts.</p> : (
              <ul data-testid="alerts">
                {alerts.alerts.map((a) => (
                  <li key={a.alert_id} data-testid={`alert-${a.alert_id}`} className={/critical|NOT commence|disease/i.test(a.summary || '') ? 'is-bad' : ''} style={{ marginBottom: 6 }}>
                    <span className="imi-alert-text"><b>{a.summary}</b> ({hhmm(a.created_at)}){a.updates ? `, updated ${a.updates} time(s)` : ''}.{' '}
                    {a.seen_by.length ? <span data-testid="seen-by" className="imi-seen">Seen by {a.seen_by.map((s) => `${s.by} at ${hhmm(s.at)}`).join('; ')}.</span> : <span className="imi-unseen">Not seen yet.</span>}</span>{' '}
                    {alerts.can_ack && !a.seen_by_me ? <button data-testid={`ack-${a.alert_id}`} onClick={() => ack(a.alert_id)}>I have seen this</button> : null}
                  </li>
                ))}
              </ul>
            )
          ) : <p>{alerts && alerts.error ? `Could not load (${alerts.error}).` : 'Loading...'}</p>}
          </>}

          <ManagerExtras me={me} refresh={refresh} tick={tick} auto={tickAuto} setNote={setNote} />
          <SiteSettings me={me} tick={tick} auto={tickAuto} setNote={setNote} />
          <Cars me={me} tick={tick} auto={tickAuto} setNote={setNote} />
          <Reports me={me} setNote={setNote} />

          {c015 ? <C015Print c={c015} onClose={() => setC015(null)} /> : null}

          {ledger ? (
            <section data-testid="ledger">
              <h2>Ledger {ledger.abattoir_code} {ledger.record_date} {ledger.shift}</h2>
              {ledger.error ? <p>Could not load ({ledger.error}).</p> : (
                <>
                  <p data-testid="chain-check">{ledger.chain_check.ok ? 'Chain checked: every line fits.' : `Chain check FAILED at line ${ledger.chain_check.first_bad_line}: ${ledger.chain_check.problem}`}</p>
                  {/* Louis, section 2A: each entry in the inspector's words (text, from backend/ledger/words.py); what = the technical line, for an older server */}
                  <ol>{ledger.events.map((e) => <li key={e.chain_seq} data-testid="ledger-line">{hhmm(e.recorded_at)} {e.text || e.what}{e.late ? <b data-testid="ledger-late" style={{ color: 'var(--warn)' }}> [{e.late_text}]</b> : null}{e.changed_unseen ? <b data-testid="ledger-unseen" style={{ color: 'var(--warn)' }}> [{e.changed_unseen_text}]</b> : null}</li>)}</ol>
                  {ledger.history && ledger.history.length ? (
                    <div data-testid="history"><h3>History of changes</h3><ul>{ledger.history.map((h, i) => <li key={i}>{h.what || `${h.item_key} #${h.slot}`}: {h.old_text ?? h.old} to {h.new_text ?? h.new} ({h.route_text || h.route}, {h.changed_by}, {hhmm(h.changed_at)}): {h.reason}</li>)}</ul></div>
                  ) : null}
                </>
              )}
              <button onClick={() => setLedger(null)}>Close the ledger</button>
            </section>
          ) : null}
          </>}
        </>
      )}
    </main>
        </div>
      </div>
    </div>
  );
}
