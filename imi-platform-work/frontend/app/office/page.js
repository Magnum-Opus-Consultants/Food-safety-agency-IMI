'use client';
// The office website, built to Louis's design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026) on the real server.
// Ethan, 30 Nov 2026: "make the website exactly as his design so we can start fresh with everything working". This file is the frame
// (the design's header, tabs, "More" menu and role note); every tab is its own file in ./pages (see ./pages/registry.js).
// The tab is kept in the address (?p=<tab>) so a reload or a link opens the same tab. The design's "Viewing as" demo switch and its
// "Real register / Demo data" switch are demo-only: here the role is the signed-in person's own, and there is one set of data.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ensureCsrf } from '../../lib/web-api';
import { PAGES, locked, viewOf } from './views';
import { PAGE_COMPONENTS, PAGE_COUNTS } from './pages/registry';
import './louis.css';

function readParams() {
  if (typeof window === 'undefined') return {};
  return Object.fromEntries(new URLSearchParams(window.location.search).entries());
}

// The sign-in, as the IMI Inspector app's own sign-in screen (Ethan, 30 Nov 2026: "make it like the app"; imi-flutter
// lib/ui/screens/sign_in_screen.dart): the meat photo under the dark green veil, the white IMI tile, the title and the line under it,
// the white card with "Sign in", the two rounded boxes (the password can be shown), the full-width green button, the one-time-code line,
// and the app's own "Login" message box with its words for each refusal.
const SIGNIN_WORDS = {
  401: 'Login Particulars Entered is Not Correct',
  403: 'User or your Organisation account is no longer valid',
  429: 'Too many wrong tries. Wait 15 minutes, then try again.',
  network: 'No connection to the server. Check the internet connection, then try again.',
  other: 'There is an error with this login.\nPlease contact your company representative.',
};

function SignIn({ onDone }) {
  const [login, setLogin] = useState('');
  const [pw, setPw] = useState('');
  const [show, setShow] = useState(false);
  const [alert, setAlert] = useState('');
  const [busy, setBusy] = useState(false);
  async function go(e) {
    e.preventDefault();
    if (busy) return;
    if (!login.trim() || !pw) { setAlert('Type your login name and your password.'); return; }
    setBusy(true);
    let r;
    try {
      await ensureCsrf();
      r = await api('auth/login', { method: 'POST', body: { login_name: login.trim(), password: pw, client: 'web' } });
    } catch {
      r = null;
    }
    setBusy(false);
    if (r && r.status === 200) { setPw(''); onDone(); return; }
    setAlert(!r ? SIGNIN_WORDS.network : SIGNIN_WORDS[r.status] || SIGNIN_WORDS.other);
  }
  return (
    <div className="si-page" data-testid="signin-page">
      <div className="si-veil" />
      <div className="si-col">
        <div className="si-tile" aria-hidden="true">IMI</div>
        <h1 className="si-title">IMI office</h1>
        <p className="si-sub">Food Safety Agency · Independent Meat Inspection</p>
        <form className="si-card" onSubmit={go} data-testid="signin" noValidate>
          <h2>Sign in</h2>
          <p className="si-lead">For head office, regional managers, vets and the Department.</p>
          <label className="si-field">
            <input data-testid="login-name" autoComplete="username" placeholder=" " value={login} onChange={(e) => setLogin(e.target.value)} />
            <span>Login name</span>
          </label>
          <label className="si-field si-pw">
            <input data-testid="login-password" type={show ? 'text' : 'password'} autoComplete="current-password" placeholder=" " value={pw} onChange={(e) => setPw(e.target.value)} />
            <span>Password</span>
            <button type="button" className="si-eye" data-testid="show-password" aria-label={show ? 'Hide the password' : 'Show the password'} title={show ? 'Hide the password' : 'Show the password'} onClick={() => setShow((s) => !s)}>
              <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">{show
                ? <path fill="currentColor" d="M12 7c2.76 0 5 2.24 5 5 0 .65-.13 1.26-.36 1.83l2.92 2.92c1.51-1.26 2.7-2.89 3.43-4.75-1.73-4.39-6-7.5-11-7.5-1.4 0-2.74.25-3.98.7l2.16 2.16C10.74 7.13 11.35 7 12 7zM2 4.27l2.28 2.28.46.46A11.8 11.8 0 0 0 1 12c1.73 4.39 6 7.5 11 7.5 1.55 0 3.03-.3 4.38-.84l.42.42L19.73 22 21 20.73 3.27 3 2 4.27zM7.53 9.8l1.55 1.55c-.05.21-.08.43-.08.65 0 1.66 1.34 3 3 3 .22 0 .44-.03.65-.08l1.55 1.55c-.67.33-1.41.53-2.2.53-2.76 0-5-2.24-5-5 0-.79.2-1.53.53-2.2zm4.31-.78 3.15 3.15.02-.16c0-1.66-1.34-3-3-3l-.17.01z" />
                : <path fill="currentColor" d="M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zM12 17c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5zm0-8c-1.66 0-3 1.34-3 3s1.34 3 3 3 3-1.34 3-3-1.34-3-3-3z" />}</svg>
            </button>
          </label>
          <button type="submit" className="si-go" data-testid="login-go" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
          <p className="si-foot">Forgot your password? Your manager gives you a one-time code.</p>
        </form>
      </div>
      {alert ? (
        <div className="si-alert-back" role="presentation">
          <div className="si-alert" role="alertdialog" aria-labelledby="si-alert-t" data-testid="login-popup">
            <h3 id="si-alert-t">Login</h3>
            <p data-testid="login-msg">{alert}</p>
            <div className="si-alert-acts"><button type="button" data-testid="login-popup-ok" onClick={() => setAlert('')} autoFocus>OK</button></div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

// The side navigation's icons: the Lucide line icon set (ISC licence, lucide.dev), one per section of Louis's design.
const ICONS = {
  morning: '<path d="M12 2v8"/><path d="m4.93 10.93 1.41 1.41"/><path d="M2 18h2"/><path d="M20 18h2"/><path d="m19.07 10.93-1.41 1.41"/><path d="M22 22H2"/><path d="m8 6 4-4 4 4"/><path d="M16 18a4 4 0 0 0-8 0"/>',
  abattoirs: '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
  daily: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="M8 14h.01"/><path d="M12 14h.01"/><path d="M16 14h.01"/><path d="M8 18h.01"/><path d="M12 18h.01"/><path d="M16 18h.01"/>',
  visits: '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
  sched: '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
  nc: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  evals: '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/>',
  people: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  reports: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 18v-2"/><path d="M12 18v-4"/><path d="M16 18v-6"/>',
  input: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  compliance: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  has: '<path d="M7 16.3c2.2 0 4-1.83 4-4.05 0-1.16-.57-2.26-1.71-3.19S7.29 6.75 7 5.3c-.29 1.45-1.14 2.84-2.29 3.76S3 11.1 3 12.25c0 2.22 1.8 4.05 4 4.05z"/><path d="M12.56 6.6A10.97 10.97 0 0 0 14 3.02c.5 2.5 2 4.9 4 6.5s3 3.5 3 5.5a6.98 6.98 0 0 1-11.91 4.97"/>',
  classify: '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
  layouts: '<rect width="18" height="7" x="3" y="3" rx="1"/><rect width="9" height="7" x="3" y="14" rx="1"/><rect width="5" height="7" x="16" y="14" rx="1"/>',
  access: '<path d="M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z"/><circle cx="16.5" cy="7.5" r=".5" fill="currentColor"/>',
  questions: '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
  menu: '<line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/><line x1="4" x2="20" y1="18" y2="18"/>',
  close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  chev: '<path d="m9 18 6-6-6-6"/>',
  auto: '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
  light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  dark: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  fold: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/><path d="m16 15-3-3 3-3"/>',
  unfold: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/><path d="m14 9 3 3-3 3"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
  signout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
  manager: '<rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/>',
};
function Ico({ id, size = 20 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
    dangerouslySetInnerHTML={{ __html: ICONS[id] || '' }} />;
}
const THEMES = { auto: 'Automatic (as this device)', light: 'Light', dark: 'Dark' };
const lsGet = (k) => { try { return window.localStorage.getItem(k); } catch { return null; } };
const lsSet = (k, v) => { try { window.localStorage.setItem(k, v); } catch { /* a private window keeps nothing */ } };

export default function Office() {
  const [me, setMe] = useState(undefined);              // undefined = not checked yet, null = not signed in
  const [params, setParams] = useState({});
  const [paramsOf, setParamsOf] = useState({});         // each section keeps its own place (an open abattoir, a CAR ...)
  const [moreOpen, setMoreOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);      // the side navigation on a phone
  const [collapsed, setCollapsed] = useState(false);    // the side navigation folded to its icons (desktop)
  const [narrow, setNarrow] = useState(false);          // tablet / phone: the side navigation is a slide-in menu
  const menuBtnRef = useRef(null);
  const closeBtnRef = useRef(null);
  const wasOpen = useRef(false);
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 1060px)');
    const on = () => setNarrow(mq.matches);
    on(); mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);
  useEffect(() => {                                     // the open phone menu takes the focus and stops the page behind from scrolling
    if (menuOpen) {
      wasOpen.current = true;
      document.body.style.overflow = 'hidden';
      setTimeout(() => closeBtnRef.current && closeBtnRef.current.focus(), 30);
    } else {
      document.body.style.overflow = '';
      if (wasOpen.current) { wasOpen.current = false; menuBtnRef.current && menuBtnRef.current.focus(); }
    }
    return () => { document.body.style.overflow = ''; };
  }, [menuOpen]);
  const [theme, setTheme] = useState('auto');
  const [counts, setCounts] = useState({});
  const [note, setNote] = useState('');

  // Who is signed in. Only 401 / 403 mean "not signed in": a server that is restarting or out of reach (5xx, no answer) is asked again
  // a few seconds later, so a short outage never throws a signed-in person back to the sign-in page.
  const loadMe = useCallback(async () => {
    for (let i = 0; i < 20; i += 1) {
      let r;
      try { r = await api('auth/me'); } catch { r = { status: 0 }; }
      if (r.status === 200) { setMe(r.data); return; }
      if (r.status === 401 || r.status === 403) { setMe(null); return; }
      await new Promise((ok) => setTimeout(ok, Math.min(1500 * (i + 1), 6000)));
    }
    setMe(null);
  }, []);
  useEffect(() => {
    const p0 = readParams();
    setParams(p0); setParamsOf(p0.p ? { [p0.p]: p0 } : {});
    setTheme(lsGet('imi-office-theme') || 'auto');
    setCollapsed(lsGet('imi-office-side') === 'collapsed');
    const inMore = PAGES.some((x) => x.id === p0.p && x.more);
    setMoreOpen(inMore || lsGet('imi-office-more') === 'open');
    loadMe();
  }, [loadMe]);
  useEffect(() => {                                     // Escape closes the side navigation on a phone
    if (!menuOpen) return undefined;
    const esc = (e) => { if (e.key === 'Escape') setMenuOpen(false); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [menuOpen]);
  useEffect(() => {
    const back = () => { const p1 = readParams(); setParams(p1); setMenuOpen(false); if (p1.p) setParamsOf((o) => ({ ...o, [p1.p]: p1 })); };
    window.addEventListener('popstate', back);
    return () => window.removeEventListener('popstate', back);
  }, []);

  const view = me ? viewOf(me) : null;
  const page = params.p && PAGES.some((x) => x.id === params.p) ? params.p : 'morning';

  // came from the manager pages before signing in (/office?next=manager): the one sign-in page, then straight back there. Only that one
  // place is accepted, so the address cannot send anyone to another site.
  useEffect(() => {
    if (me && params.next === 'manager') window.location.replace('/manager');
  }, [me, params.next]);

  // came from "Download the app" before signing in (/office?download=1): once signed in, the download starts by itself
  useEffect(() => {
    if (!me || params.download !== '1') return;
    window.history.replaceState(null, '', `${window.location.pathname}?p=${page}`);
    setParams((o) => { const n = { ...o }; delete n.download; return n; });
    window.location.href = '/download/app';
  }, [me, params.download]);   // eslint-disable-line react-hooks/exhaustive-deps

  // go('nc', { id: '...' }): open a section (and what in it), as the design's go(page)
  const go = useCallback((p, extra = {}) => {
    const next = { p, ...extra };
    const qs = new URLSearchParams(Object.entries(next).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString();
    window.history.pushState(null, '', `${window.location.pathname}?${qs}`);
    setParams(next); setParamsOf((o) => ({ ...o, [p]: next })); setNote(''); setMenuOpen(false);
    window.scrollTo(0, 0);
  }, []);

  // the small numbers next to the sections (the design shows them on Abattoirs, Non-compliances and Your input)
  useEffect(() => {
    if (!view) return;
    let alive = true;
    Object.entries(PAGE_COUNTS).forEach(([id, fn]) => {
      if (locked(view, id)) return;
      Promise.resolve(fn({ api, view })).then((n) => { if (alive && n !== null && n !== undefined) setCounts((c) => ({ ...c, [id]: n })); }).catch(() => {});
    });
    return () => { alive = false; };
  }, [me]);   // eslint-disable-line react-hooks/exhaustive-deps

  function chooseTheme(next) {
    setTheme(next); lsSet('imi-office-theme', next);
  }
  function toggleSide() {
    setCollapsed((c) => { lsSet('imi-office-side', c ? 'open' : 'collapsed'); return !c; });
  }
  function toggleMore() {
    setMoreOpen((o) => { lsSet('imi-office-more', o ? 'closed' : 'open'); return !o; });
  }
  async function signOut() {
    await api('auth/logout', { method: 'POST', body: {} });
    setMe(null);
  }
  const themeAttr = theme === 'auto' ? undefined : theme;

  if (me === undefined) return <div className="imi-louis" data-theme={themeAttr}><div className="boot" data-testid="boot"><span className="brand-tile">IMI</span><span className="muted">Loading the office...</span></div></div>;
  if (!me) return <div className="imi-louis" data-theme={themeAttr}><SignIn onDone={loadMe} /></div>;
  if (!view) {
    return (
      <div className="imi-louis" data-theme={themeAttr}><div className="wrap">
        <header className="top"><h1><small>Food Safety Agency · IMI office</small>Independent Meat Inspection (IMI)</h1></header>
        <main><div className="card" data-testid="inspector-only"><p>You are signed in as an inspector. Your work is in the IMI Inspector app, or on the inspector page in this browser.</p>
          <p><a href="/phone">Open the inspector page</a> · <button onClick={signOut}>Sign out</button></p></div></main>
      </div></div>
    );
  }

  const cur = PAGES.find((x) => x.id === page);
  const mainPages = PAGES.filter((x) => !x.more);
  const morePages = PAGES.filter((x) => x.more);
  const curMore = morePages.some((x) => x.id === page);
  const item = (x) => {
    const lk = locked(view, x.id);
    const on = page === x.id;
    const n = counts[x.id];
    return (
      <li key={x.id}>
        <button type="button" aria-current={on ? 'page' : undefined} aria-selected={on} data-nav={x.id} data-testid={`nav-${x.id}`}
          className={`side-item${on ? ' on' : ''}${lk ? ' locked' : ''}`} title={collapsed ? x.label : undefined} onClick={() => go(x.id)}>
          <Ico id={x.id} />
          <span className="side-label">{x.label}</span>
          {lk ? <span className="cnt">not shown</span> : n !== undefined ? <span className={`cnt${x.id === 'nc' && n > 0 ? ' cnt-alert' : ''}`}>{n}</span> : null}
        </button>
      </li>
    );
  };
  const initials = (me.display_name || '?').replace(/\(.*?\)/g, '').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  return (
    <div className={`imi-louis shell${collapsed ? ' side-collapsed' : ''}`} data-theme={themeAttr}>
      {/* the side navigation: every section of Louis's design in its order, his "More" sections as their own group (Ethan, 30 Nov 2026:
          "add a proper navigation"); on a phone it opens from the menu button */}
      <a href="#imi-main" className="skip-link">Skip to the content</a>
      <aside className={`side${menuOpen ? ' open' : ''}`} data-testid="side" aria-label="Sections" inert={narrow && !menuOpen ? true : undefined}>
        <div className="side-brand">
          <span className="side-brand-t"><b>IMI office</b><small>Food Safety Agency</small></span>
          <button type="button" ref={closeBtnRef} className="side-close" aria-label="Close the menu" onClick={() => setMenuOpen(false)}><Ico id="close" /></button>
          <button type="button" className="side-toggle" data-testid="side-toggle" aria-label={collapsed ? 'Expand the menu' : 'Collapse the menu'} title={collapsed ? 'Expand the menu' : 'Collapse the menu'}
            aria-expanded={!collapsed} onClick={toggleSide}><Ico id={collapsed ? 'unfold' : 'fold'} size={16} /></button>
        </div>
        <nav data-testid="nav" aria-label="Sections">
          <ul className="side-list">{mainPages.map(item)}</ul>
          <button type="button" className={`side-group${curMore ? ' has-on' : ''}`} data-more data-testid="nav-more" aria-expanded={moreOpen} onClick={toggleMore}>
            <span className="side-label">More</span><span className={`chev${moreOpen ? ' open' : ''}`}><Ico id="chev" size={16} /></span>
          </button>
          <ul className="side-list" data-testid="more-menu" hidden={!moreOpen}>{morePages.map(item)}</ul>
        </nav>
        <div className="side-foot">
          {/* to the manager pages (today's mornings, the ledger, the vet's confirmation) and back (Ethan, 30 Nov 2026) */}
          <a href="/manager" className="side-dl side-mgr" data-testid="to-manager" title={collapsed ? "Manager tools: today, ledger, vet" : "Today’s mornings, the ledger of each day and the vet’s confirmation"}><Ico id="manager" size={18} /><span className="side-label">Manager tools</span></a>
          <a href="/download/app" className="side-dl" data-testid="download-app" title={collapsed ? 'Download the app' : undefined}><Ico id="download" size={18} /><span className="side-label">Download the app</span></a>
          {/* the colour mode, beside the app download (Ethan, 30 Nov 2026): the device's own setting by default, or always light / dark */}
          <div className="theme-seg" role="radiogroup" aria-label="Colour mode" data-testid="theme">
            {[['auto', 'Device'], ['light', 'Light'], ['dark', 'Dark']].map(([k, w]) => (
              <button key={k} type="button" role="radio" aria-checked={theme === k} data-testid={`theme-${k}`} className={theme === k ? 'on' : ''}
                title={THEMES[k]} onClick={() => chooseTheme(k)}><Ico id={k} size={16} /><span>{w}</span></button>
            ))}
          </div>
          <button type="button" className="side-signout" data-testid="signout" onClick={signOut} title={collapsed ? 'Sign out' : undefined}><Ico id="signout" size={18} /><span className="side-label">Sign out</span></button>
          <p className="side-dev">Development: made-up data only, nothing is sent to anyone</p>
          {/* who is signed in: the bottom corner of the side navigation (Ethan, 30 Nov 2026) */}
          <div className="side-who" data-testid="side-who" title={collapsed ? `Signed in as ${me.display_name}, ${view.name}` : undefined}>
            <span className="avatar" aria-hidden="true">{initials}</span>
            <span className="who-block">
              <span className="who-cap">Signed in as</span>
              <b data-testid="who">{me.display_name}</b>
              <small data-testid="role-name">{view.name}{view.readOnly ? ' (read-only)' : ''}</small>
            </span>
          </div>
        </div>
      </aside>
      {menuOpen ? <div className="side-scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" /> : null}

      <div className="shell-body">
        <header className="topbar">
          <button type="button" ref={menuBtnRef} className="menu-btn" data-testid="menu-btn" aria-label="Open the menu" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}><Ico id="menu" size={22} /></button>
          <div className="topbar-title">
            <small>Food Safety Agency · IMI office</small>
            <h1><span className="t-wide">Independent Meat Inspection (IMI)</span><span className="t-narrow" data-testid="page-title">{cur.label}</span></h1>
          </div>
          <div className="topbar-right">
            <span className="banner" data-testid="demo-banner">Development: made-up data only, nothing is sent to anyone</span>
          </div>
        </header>
        <div className="wrap content">
          <div className="rolenote" data-testid="rolenote">{view.note}</div>
          {note ? <div className="rolenote note-ok" data-testid="note" role="status">{note}</div> : null}
          <main data-testid="main" id="imi-main" tabIndex={-1}>
            {locked(view, page) ? <div className="card" data-testid="not-shown"><h2>{cur.label}</h2><p>{cur.label} is not shown to {view.name}.</p></div> : null}
            {/* every section the role may see is loaded at once, right after sign-in, and kept: opening a section shows it at once
                (Ethan, 30 Nov 2026: "make sure it loads everything ... loads all before hand") */}
            {PAGES.filter((x) => !locked(view, x.id)).map((x) => {
              const Comp = PAGE_COMPONENTS[x.id];
              const on = x.id === page;
              return (
                <section key={x.id} data-section={x.id} hidden={!on} aria-hidden={!on}>
                  {Comp ? <Comp me={me} view={view} go={go} params={on ? params : (paramsOf[x.id] || { p: x.id })} setNote={on ? setNote : () => {}} /> : null}
                </section>
              );
            })}
          </main>
        </div>
      </div>
    </div>
  );
}
