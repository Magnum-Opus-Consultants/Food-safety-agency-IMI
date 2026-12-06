'use client';
// Item 11: the inspector's phone page (red meat Morning). Works with NO signal: every touch is saved on the phone at once
// (IndexedDB) and put in the outbox; the outbox is sent when there is signal; the server keeps each message once.
// The rules are the shared rules module (lib/rules/morning.mjs, the same vectors as the server). A PIN opens the page;
// it is checked on the phone only. Nothing is sent anywhere except this page's own server.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import * as R from '../../lib/rules/morning.mjs';
import { Outbox, REASON_TEXT, clearRead, retryDelay, shownNeeds, statusLines, undoRefused, wire } from '../../lib/phone/outbox.mjs';
import { browserSha1, recordId } from '../../lib/phone/ids.mjs';
import * as S from '../../lib/phone/store.js';
import { deriveMorning } from '../../lib/phone/view.mjs';
import { afterSync, commitChange, sendableBatch, withMessage } from '../../lib/phone/commit.mjs';
import { adoptSnapshot, baseFor, markSeen, mergeSnapshot, noteAccepted } from '../../lib/phone/seen.mjs';
import { applyOwnerMap, claimMap, identityChanged, legacyKey, legacyOwners, maskLogin, migrateLegacy, normaliseLogin, ownerLabel, ownerOf, partitionFor, signedIn, visibleDays } from '../../lib/phone/days.mjs';
import { MAX_PIN_FAILS, PIN_RE, checkPin, makePin } from '../../lib/phone/pin.js';
import { formForDay, settingsForNewDay } from '../../lib/phone/dayform.mjs';
import { MorningView, NcView, CarsView, BIG, Btn, Field } from './screens';
import { ProductionView } from './production';
import { EndOfDayView } from './endofday';
import * as P from '../../lib/phone/production.mjs';
import { LIMITS, clip, cutMessage, tooLong } from '../../lib/phone/limits.mjs';
import { answerName, answerText, prodName, refusalSentence } from '../../lib/phone/words.mjs';
import { staffCacheFrom, staffChoices, staffNeedsRefresh } from '../../lib/phone/staff.mjs';
import { carActions } from '../../lib/phone/car.mjs';
import './phone.css';             // Louis's phone design (28 Nov 2026): look only, scoped to .imi-ph

const SA_DATE = new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Johannesburg', year: 'numeric', month: '2-digit', day: '2-digit' });
const SA_TIME = new Intl.DateTimeFormat('en-ZA', { timeZone: 'Africa/Johannesburg', hour: '2-digit', minute: '2-digit', hour12: false });
const hhmm = (d) => SA_TIME.format(d instanceof Date ? d : new Date(d));
const sha256 = async (s) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s))), (x) => x.toString(16).padStart(2, '0')).join('');
const newSalt = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, '0')).join('');

// Web inspector page (28 Nov 2026; FSA: an inspector with a computer at the abattoir does in the browser what the app does): the top of the
// page names who is signed in and as what. The roles in words are the office website's and the app's. The roles come from the server
// (auth/me, kept in memory only); with no signal, from the set-up this phone already keeps (it carries the same person block).
const ROLE_WORDS = { inspector: 'Inspector', veterinarian: 'Vet', arm: 'Assistant regional manager', rm: 'Regional manager', ho: 'Head office', imi_manager: 'IMI manager' };
const roleWords = (roles) => (roles || []).map((r) => ROLE_WORDS[r] || r).join(' · ');
function whoOf(a, su, me) {
  if (!signedIn(a) || !a.person) return null;
  const pid = a.person.person_id;
  const src = pid && me && me.person_id === pid ? me : pid && su && su.person && su.person.person_id === pid ? su.person : null;
  return { name: (src && src.display_name) || ownerLabel(a) || '', role: src ? roleWords(src.roles) : '' };
}

// Fix batch 8 (P2-A): the page mark the server asks for on the phone sign-in and on every call with a phone pass (people/auth.py
// PHONE_PAGE_MARK). An older phone page does not send it and is refused with code client_too_old.
const PHONE_PAGE_MARK = '2';

// The server says this page is out of date: load the page again, once per opening (with signal the new page comes; with none the
// refusal's own text stays on the screen: "open this page again with signal").
function tooOld() {
  try {
    if (sessionStorage.getItem('imi-too-old-reload')) return;
    sessionStorage.setItem('imi-too-old-reload', '1');
    window.location.reload();
  } catch { /* no session storage: the text on the screen says what to do */ }
}

async function call(path, { method = 'GET', body, token } = {}) {
  try {
    const r = await fetch('/api/v1/' + path, {
      method, cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-IMI-Phone-Page': PHONE_PAGE_MARK, ...(token ? { Authorization: 'Bearer ' + token } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    let data = {};
    try { data = await r.json(); } catch { data = {}; }
    if (data && data.code === 'client_too_old') tooOld();
    return { status: r.status, body: data };
  } catch {
    return { status: 0, body: null };          // no signal, or the server did not answer
  }
}

// Production (build spec 29 Nov 2026): the production definition of each species group of this person's abattoirs (species, conditions,
// offal items, limits, checks), kept on the phone (key prodDefs) so Production works with no signal. Only an answer that IS a definition
// is kept; with no signal or a refusal the copy already on the phone stays. `only` = the groups to fetch (all of the set-up's when null).
async function fetchProdDefs(token, setup, kept, only = null) {
  const defs = { ...(kept || {}) };
  let changed = false;
  for (const grp of new Set(((setup && setup.abattoirs) || []).map(P.groupOf))) {
    if (only && !only.includes(grp)) continue;
    const r = await call(`production/definition?species_group=${encodeURIComponent(grp)}`, { token });
    if (r.status === 200 && P.defLooksRight(r.body)) { defs[grp] = r.body; changed = true; }
  }
  return { defs, changed };
}

// PICKLIST (batch A part 2): the FSA people of this person's abattoir(s), kept on the phone for the Raise screen (works with no signal).
// No signal or a refusal: nothing is kept and nothing is shown as wrong (the Raise screen falls back to the typed name and says so).
async function fetchStaff(token, login) {
  const r = await call('phone/fsa-people', { token });
  const c = r.status === 200 ? staffCacheFrom(r.body, login, Date.now()) : null;
  if (c) { try { await S.put('staffList', c); } catch { return null; } }
  return c;
}

function SignIn({ onDone }) {
  const [name, setName] = useState('');
  const [pw, setPw] = useState('');
  const [msg, setMsg] = useState('');
  async function go(e) {
    e.preventDefault();
    setMsg('Signing in...');
    const r = await call('auth/login', { method: 'POST', body: { login_name: name, password: pw, client: 'phone', device_label: 'phone page' } });
    setPw('');
    if (r.status !== 200) { setMsg(r.status === 0 ? 'No signal. Signing in needs signal once.' : (r.body.detail || `Refused (${r.status}).`)); return; }
    // fix batch 7 (P2-1): the phone keeps the person id and the hint, never the login name (it may be the person's ID number)
    // fix batch 8 (P3-4): and, until it is saved, the claim: the fingerprint of the typed login name (only if this phone has a salt)
    let claim = null;
    try { const salt = await S.get('ownerSalt'); if (salt) claim = await legacyKey(salt, normaliseLogin(name), sha256); } catch { claim = null; }
    const auth = { token: r.body.token, device_id: r.body.device_id, person: { display_name: r.body.display_name, person_id: r.body.person_id, login_hint: r.body.login_hint },
                   ...(claim ? { claim } : {}) };
    const su = await call('setup', { token: auth.token });
    const fm = await call('forms/RM-MORNING/current', { token: auth.token });
    if (su.status !== 200 || fm.status !== 200) { setMsg('Signed in, but the set-up could not be fetched. Try again.'); return; }
    const known = (await S.get('forms')) || {};
    await S.put('auth', auth); await S.put('setup', su.body); await S.put('form', fm.body); await S.put('pinFails', 0);
    await S.put('forms', { ...known, [fm.body.form_version_id]: fm.body });    // form v2: every form this phone has, by id
    await fetchStaff(auth.token, ownerOf(auth));                                 // PICKLIST: kept for the Raise screen
    try {                                                                        // Production: the definition(s), kept for no signal
      const pd = await fetchProdDefs(auth.token, su.body, await S.get('prodDefs'));
      if (pd.changed) await S.put('prodDefs', pd.defs);
    } catch { /* not kept: fetched again when the page opens with signal */ }
    onDone(auth, normaliseLogin(name));     // what he typed, normalised, only to claim work the older phone code kept under his login name
  }
  return (
    <form onSubmit={go} data-testid="phone-signin" className="ph-panel">
      <h2>Sign in (once, with signal)</h2>
      <Field label="Login name"><input aria-label="Login name" data-testid="ph-login" style={BIG.input} value={name} onChange={(e) => setName(e.target.value)} autoComplete="username" /></Field>
      <Field label="Password"><input aria-label="Password" data-testid="ph-password" style={BIG.input} type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" /></Field>
      <Btn testid="ph-login-go" type="submit" className="ph-primary">Sign in</Btn>
      <p data-testid="ph-login-msg" role="status" className="ph-msg">{msg}</p>
    </form>
  );
}

function PinPad({ mode, onDone }) {
  const [pin, setPin] = useState('');
  const [pin2, setPin2] = useState('');
  const [msg, setMsg] = useState('');
  async function go(e) {
    e.preventDefault();
    if (mode === 'set') {
      if (!PIN_RE.test(pin)) { setMsg('Use 4 to 6 digits.'); return; }
      if (pin !== pin2) { setMsg('The two PINs differ.'); return; }
      await S.put('pin', await makePin(pin));
      onDone(true);
    } else {
      const ok = await checkPin(pin, await S.get('pin'));
      setPin('');
      if (ok) { await S.put('pinFails', 0); onDone(true); return; }
      const n = ((await S.get('pinFails')) || 0) + 1;
      await S.put('pinFails', n);
      if (n >= MAX_PIN_FAILS) { await S.del('auth'); await S.del('pin'); await S.del('staffList'); onDone(false); return; }   // the outbox is KEPT
      setMsg(`Wrong PIN (${n} of ${MAX_PIN_FAILS}).`);
    }
  }
  return (
    <form onSubmit={go} data-testid={`pin-${mode}`} className="ph-panel">
      <h2>{mode === 'set' ? 'Choose a PIN (4 to 6 digits). It stays on this phone.' : 'Enter your PIN'}</h2>
      <Field label="PIN"><input aria-label="PIN" data-testid="pin1" style={BIG.input} inputMode="numeric" type="password" value={pin} onChange={(e) => setPin(e.target.value)} /></Field>
      {mode === 'set' ? <Field label="PIN again"><input aria-label="PIN again" data-testid="pin2" style={BIG.input} inputMode="numeric" type="password" value={pin2} onChange={(e) => setPin2(e.target.value)} /></Field> : null}
      <Btn testid="pin-go" type="submit" className="ph-primary">{mode === 'set' ? 'Save PIN' : 'Open'}</Btn>
      <p data-testid="pin-msg" role="status" className="ph-msg ph-msg-bad">{msg}</p>
    </form>
  );
}

export default function Phone() {
  const [boot, setBoot] = useState(false);
  const [auth, setAuth] = useState(null);
  const [hasPin, setHasPin] = useState(false);
  const [unlocked, setUnlocked] = useState(false);
  const [setup, setSetup] = useState(null);
  const [form, setForm] = useState(null);
  const [forms, setForms] = useState({});      // form v2: every fetched form version, by id (a day is judged by its OWN version)
  const [days, setDays] = useState({});
  const [dayId, setDayId] = useState(null);
  const [view, setView] = useState('home');
  const [ncFrom, setNcFrom] = useState('home');
  const [ncPrefill, setNcPrefill] = useState(null);      // A15 walk fix: a replacement CAR is raised from the withdrawn one
  const [ncClosed, setNcClosed] = useState(false);       // 29 Nov 2026 (as the app): a submitted day takes no new non-conformance here
  const [sec, setSec] = useState('preop');              // the Morning's section (Pre-operational, Ante-mortem, Result)
  // QA defect 5 (14 Nov 2026): the phone's Back button stepped OUT of the page. Each move to another screen of the phone adds a browser
  // history entry of the page's own, so Back steps back through the phone's screens; from the three parts (no entry of ours left) Back
  // leaves the page as usual, so nobody is trapped. depth = how many of our entries are on top of the page's first one.
  const depth = useRef(0);
  const nav = useCallback((v, s = 'preop') => {
    if (v === 'home') {
      if (depth.current > 0) { window.history.go(-depth.current); return; }      // popstate below shows the three parts
      setView('home'); setSec('preop'); return;
    }
    depth.current += 1;
    window.history.pushState({ imi: true, view: v, sec: s, d: depth.current }, '');
    setView(v); setSec(s);
  }, []);
  const back = useCallback((fallback) => { if (depth.current > 0) window.history.back(); else { setView(fallback); setSec('preop'); } }, []);
  useEffect(() => {
    const st0 = window.history.state;
    depth.current = st0 && st0.imi ? st0.d : 0;        // a reload on one of our entries: the screens start at the three parts
    const onPop = (e) => {
      const st = e.state;
      if (st && st.imi) { depth.current = st.d; setView(st.view); setSec(st.sec || 'preop'); } else { depth.current = 0; setView('home'); setSec('preop'); }
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  const [ob, setOb] = useState(() => new Outbox());
  const [signInAgain, setSignInAgain] = useState(false);
  const [online, setOnline] = useState(true);
  const [fh, setFh] = useState(null);
  const [notes, setNotes] = useState([]);
  const [staffList, setStaffList] = useState(null);     // PICKLIST: lib/phone/staff.mjs
  const staffRef = useRef(null); staffRef.current = staffList;
  const [openDays, setOpenDays] = useState(null);       // D8: the server's list of open days at this person's abattoirs (null = not asked yet or no answer)
  const [me, setMe] = useState(null);                   // the server's auth/me for this sign-in: in memory only (the store keeps only its listed things)
  const [prodDefs, setProdDefs] = useState({});         // Production: the definition per species group (key prodDefs)
  const prodDefsRef = useRef(prodDefs); prodDefsRef.current = prodDefs;
  const setupRef = useRef(setup); setupRef.current = setup;
  // Production's screen state (the sub-tab, the line, the species picked, the stopwatch): kept while the page is open, so a "Raise
  // non-conformance" from a flag comes back to the same place; a new day starts on Counts.
  const [prodUi, setProdUi] = useState({ psec: 'counts' });
  const obRef = useRef(ob); obRef.current = ob;
  const authRef = useRef(auth); authRef.current = auth;
  const daysRef = useRef(days); daysRef.current = days;
  const dayIdRef = useRef(dayId); dayIdRef.current = dayId;
  const allDaysRef = useRef({});                    // every person's days on this phone: { login name: { record id: day } }; the page shows ONE partition
  const ownerRef = useRef(null);                    // whose partition is loaded now
  const abIdsRef = useRef([]);                      // the abattoirs of the current sign-in's scope
  const saveRef = useRef(null);                     // the queue of saves (one at a time) and the outbox the store has confirmed: Fable P2-1/P2-2
  const flushing = useRef(false);
  const timer = useRef(null);

  // ---------- boot: everything comes from the phone's own store ----------
  useEffect(() => {
    (async () => {
      if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
      const [a0, p, su0, fm, by, legacy, o0, fs, sl0, salt0] = await Promise.all(['auth', 'pin', 'setup', 'form', 'daysBy', 'days', 'outbox', 'forms', 'staffList', 'ownerSalt'].map((k) => S.get(k)));
      let all = by;
      if (!all) {                                     // days saved by the earlier phone code: one flat list, now given to the person signed in then
        all = legacy ? migrateLegacy(legacy, ownerOf(a0)) : {};
        if (legacy) await S.put('daysBy', all);
      }
      let a = a0; let o = o0; let su = su0;
      // fix batch 7 (P2-1): a login name the older phone code kept (sign-in, days, outbox, staff list) becomes a salted fingerprint, in
      // ONE save. If the save fails nothing is changed in memory either: the older keys still work (ownerOf reads them) and the next
      // opening tries again.
      const olds = legacyOwners({ auth: a0, daysBy: all, outbox: o0, staffList: sl0, setup: su });
      if (olds.length) {
        // fix batch 8 (P3-1): got-or-made in one step of the store, so a second tab opening at the same moment uses the same salt
        let salt = salt0;
        try { salt = salt0 || (await S.getOrPut('ownerSalt', newSalt)); } catch { salt = null; }
        const map = {};
        const ownLogin = a0 && a0.person && !a0.person.person_id ? a0.person.login_name : null;      // his own work: his display name
        for (const l of olds) map[l] = { key: await legacyKey(salt, l, sha256), label: (l === ownLogin && a0.person.display_name) || maskLogin(l) };
        const st = applyOwnerMap({ auth: a0, daysBy: all, outbox: o0, staffList: sl0, setup: su }, map);
        const writes = { daysBy: st.daysBy, ...(o0 ? { outbox: st.outbox } : {}), ...(a0 ? { auth: st.auth } : {}), ...(sl0 ? { staffList: st.staffList } : {}), ...(su ? { setup: st.setup } : {}) };
        try {
          if (!salt) throw new Error('no salt');
          await S.putMany(writes); all = st.daysBy; a = st.auth; o = o0 ? st.outbox : o0; su = su0 ? st.setup : su0;
          // and checked: if another tab's salt is the stored one after all, this tab takes what the store holds now (its keys fit that salt)
          if ((await S.get('ownerSalt')) !== salt) {
            const [a2, by2, o2, su2] = await Promise.all(['auth', 'daysBy', 'outbox', 'setup'].map((k) => S.get(k)));
            a = a2; all = by2 || {}; o = o2; su = su2;
          }
        } catch { /* kept as it was; tried again next time */ }
      }
      // fix batch 8 (P2-A): a kept sign-in with no owner key (left by the OLDER phone page) is NOT a sign-in: the sign-in form comes, and
      // nothing is sent or added until someone signs in. It is not deleted (the next sign-in replaces it).
      if (a && !signedIn(a)) a = null;
      allDaysRef.current = all;
      ownerRef.current = ownerOf(a);
      abIdsRef.current = ((su && su.abattoirs) || []).map((x) => x.abattoir_id);
      const ob0 = o ? Outbox.fromJSON(o) : new Outbox();
      obRef.current = ob0; setOb(ob0);
      // fix batch 8 (P3-4): a claim whose save failed last time is tried again now (the kept sign-in still carries it)
      if (a && a.claim) a = await claimOwn(a, null);
      const mine = visibleDays(partitionFor(allDaysRef.current, ownerRef.current), abIdsRef.current);
      daysRef.current = mine;
      setAuth(a); setHasPin(!!p); setSetup(su); setForm(fm); setForms({ ...(fs || {}), ...(fm ? { [fm.form_version_id]: fm } : {}) }); setDays(mine);
      const last = Object.values(mine).sort((x, y) => (x.opened_at < y.opened_at ? 1 : -1))[0];
      if (last && last.date === SA_DATE.format(new Date())) setDayId(last.rid);
      setOnline(navigator.onLine);
      setStaffList(await S.get('staffList'));
      try { setProdDefs((await S.get('prodDefs')) || {}); } catch { /* none kept yet */ }
      setBoot(true);
    })();
    const on = () => { setOnline(true); flush(); };
    const off = () => setOnline(false);
    window.addEventListener('online', on); window.addEventListener('offline', off);
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const day = dayId ? days[dayId] : null;
  // form v2 (R19): the day's OWN form version, with its pinned site numbers. A day whose form is not on this phone yet is fetched below.
  const dform = useMemo(() => formForDay(forms, day), [forms, day]);
  const ev = useMemo(() => (day && dform ? R.evaluate(dform, day.chillers, day.values) : null), [day, dform]);
  useEffect(() => { if (day && dform) sha256(R.canonicalFacts(dform, day.chillers, day.values)).then(setFh); else setFh(null); }, [day, dform]);
  useEffect(() => {
    if (!day || dform || !auth || !day.server || !day.server.form_version_no) return;
    (async () => {
      const r = await call(`forms/RM-MORNING/versions/${day.server.form_version_no}`, { token: auth.token });
      if (r.status === 200 && r.body.form_version_id === day.form_version_id) {
        const next = { ...((await S.get('forms')) || {}), [r.body.form_version_id]: r.body };
        await S.put('forms', next); setForms(next);
      }
    })();
  }, [day, dform, auth]);

  // D8: on the open-day screen the phone first asks the server which days are open at this person's abattoirs, so a second
  // inspector after midnight joins the shift's record instead of making a second one. No signal: the old form is what is left.
  useEffect(() => {
    if (!boot || !auth || !unlocked || dayId || signInAgain) return undefined;
    let live = true;
    (async () => {
      const r = await call('open-days', { token: auth.token });
      if (live) setOpenDays(r.status === 200 && Array.isArray(r.body.open_days) ? r.body.open_days : null);
    })();
    return () => { live = false; };
  }, [boot, auth, unlocked, dayId, signInAgain, online]);

  // Who is signed in, and as what (the top of the page): asked of the server once the page is open, and again when the signal comes back.
  // An answer for an earlier sign-in is never shown (whoOf checks the person id; the ref check drops an answer that comes too late).
  useEffect(() => {
    if (!boot || !auth || !unlocked || signInAgain) return undefined;
    let live = true;
    (async () => {
      const r = await call('auth/me', { token: auth.token });
      if (live && authRef.current === auth && r.status === 200 && r.body && r.body.person_id) setMe(r.body);
    })();
    return () => { live = false; };
  }, [boot, auth, unlocked, signInAgain, online]);

  // Production (29 Nov 2026): with signal, the set-up is asked for again once the page is open (it carries each abattoir's tier and its
  // lines in a stable order, which Production needs; a phone signed in before keeps an older copy until then), and the production
  // definition is fetched when the phone has none or the set-up names a newer version. Only an answer for THIS person is kept.
  useEffect(() => {
    if (!boot || !auth || !unlocked || signInAgain || !online) return undefined;
    let live = true;
    (async () => {
      const a = auth;
      let cur = setupRef.current;
      const su = await call('setup', { token: a.token });
      if (!live || authRef.current !== a) return;
      if (su.status === 200 && su.body && Array.isArray(su.body.abattoirs) && su.body.person && a.person && su.body.person.person_id === a.person.person_id) {
        const ids = (x) => ((x && x.abattoirs) || []).map((y) => y.abattoir_id).sort().join('|');
        const scopeChanged = ids(cur) !== ids(su.body);
        try {
          await S.put('setup', su.body);
          cur = su.body; setSetup(su.body);
          if (scopeChanged) switchPerson(a, su.body);       // only a changed scope changes which days are shown (as at a sign-in)
        } catch { /* the kept copy stays */ }
      }
      const want = Array.from(new Set(((cur && cur.abattoirs) || []).map(P.groupOf))).filter((grp) => P.defNeedsFetch(prodDefsRef.current, cur, grp));
      if (!want.length) return;
      const pd = await fetchProdDefs(a.token, cur, prodDefsRef.current, want);
      if (!live || authRef.current !== a || !pd.changed) return;
      try { await S.put('prodDefs', pd.defs); setProdDefs(pd.defs); } catch { /* fetched again next time */ }
    })();
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [boot, auth, unlocked, signInAgain, online]);
  useEffect(() => { setProdUi({ psec: 'counts' }); }, [dayId]);
  useEffect(() => { setNcClosed(false); }, [dayId, view]);

  const [saveError, setSaveError] = useState(false);
  // The days on the screen are ONE person's. What is saved goes back into that person's own partition, with their own days that are
  // out of today's scope left as they were. With nobody signed in nothing is saved.
  // ONE save: the outbox and/or the days go to the phone's store in a single transaction (Codex round 1, finding 6), so a local change and
  // its message are never saved apart. The screen follows what was asked. If the store refuses (full, or closed) NOTHING of this change
  // is kept in memory either (the earlier state is put back), so a later save can never write half of it; the page says so and returns false.
  // The save itself is lib/phone/commit.mjs (moved there unchanged so it is tested with a failing store: Codex r2 finding C).
  // Fable P2-1/P2-2 (14 Nov 2026): saves run one after the other, and each change is BUILT when its turn comes (a function), from what the
  // store has confirmed; the sync sends only from the confirmed outbox (sendableBatch).
  const saveCtx = useMemo(() => ({ obRef, daysRef, allDaysRef, ownerRef, abIdsRef, saveRef, putMany: S.putMany, setOb, setDays, setSaveError }), []);
  const commit = useCallback((change) => commitChange(saveCtx, change), [saveCtx]);
  const saveDays = useCallback((build) => commit(() => { const d = build(); return d ? { days: d } : null; }), [commit]);

  // A sign-in: if it is another person than the one whose days are loaded, the selected day, the view, the notifications and the open-day
  // list are reset and ONLY that person's own days (of the abattoirs in their scope) are shown. The earlier person's days, and their
  // unsent messages, stay on the phone, apart, until that person signs in again.
  const switchPerson = useCallback((a, su) => {
    const login = ownerOf(a);
    const changed = identityChanged(ownerRef.current, login);
    ownerRef.current = login;
    abIdsRef.current = ((su && su.abattoirs) || []).map((x) => x.abattoir_id);
    const mine = visibleDays(partitionFor(allDaysRef.current, login), abIdsRef.current);
    daysRef.current = mine; setDays(mine);
    if (changed) {
      const last = Object.values(mine).sort((x, y) => (x.opened_at < y.opened_at ? 1 : -1))[0];        // like the start of the page: this person's day of today
      const pick = last && last.date === SA_DATE.format(new Date()) ? last.rid : null;
      dayIdRef.current = pick; setDayId(pick); setView('home'); setNotes([]); setOpenDays(null); setFh(null);
    }
    else if (dayIdRef.current && !mine[dayIdRef.current]) { dayIdRef.current = null; setDayId(null); setView('home'); }
    setAuth(a); authRef.current = a;
  }, []);

  // fix batch 7 (P2-1): the person who just signed in claims, under his person id, the work this phone kept under his login name (the older
  // phone code's key, now a salted fingerprint; or the bare name if that turn has not been saved yet). Only HIS: the key is made from what
  // he typed, and the server has just accepted that name with his password. One save, through the save queue.
  // fix batch 8 (P3-4): the claim and the sign-in without its claim are ONE save. It is checked: if it fails nothing changes (in memory
  // either), the red save line shows (commit), and the claim stays in the kept sign-in, so the next opening tries again. Returns the sign-in.
  const claimOwn = useCallback(async (a, typed) => {
    if (!a || !ownerOf(a)) return a;
    const map = claimMap(a, typed);
    if (!Object.keys(map).length) return a;
    const { claim: _done, ...after } = a;
    const ok = await commit(() => {
      const st = applyOwnerMap({ daysBy: allDaysRef.current, outbox: obRef.current.toJSON() }, map);
      return { ...(st.changed ? { outbox: Outbox.fromJSON(st.outbox), allDays: st.daysBy } : {}), ...(a.claim ? { extra: { auth: after } } : {}) };
    });
    return ok ? after : a;
  }, [commit]);

  // ---------- the sync ----------
  const refreshServer = useCallback(async (rid) => {
    const a = authRef.current; if (!a || !rid) return;
    const r = await call(`records/${rid}/state`, { token: a.token });
    if (authRef.current !== a) return;                // another person signed in while this was on its way: the answer is not theirs to see
    if (r.status === 200) {
      if (daysRef.current[rid]) {
        await saveDays(() => {                        // built when the save's turn comes (Fable P2-2)
          const d = { ...daysRef.current };
          if (!d[rid]) return null;
          // The server's answers the phone does not show yet are shown (each with its OWN ledger number); answers already shown, and answers
          // waiting to be sent, are left alone; the "seen" number never moves past an answer that was not displayed (Codex r1 finding 5).
          // QA defect 2: a DIFFERENT answer the server holds at a newer number (the regional manager settled a clash, or another inspector
          // changed it) is shown, with a note on the screen; this phone's own answers held for the manager stay while a clash is open.
          const keyOf = (x) => `${x.payload.item_key}#${x.payload.slot}`;
          const pendingKeys = new Set(obRef.current.items.filter((x) => x.record_id === rid && x.type === 'entry.set' && x.payload).map(keyOf));
          const heldKeys = new Set((obRef.current.held || []).map((h) => h.message).filter((x) => x && x.record_id === rid && x.type === 'entry.set' && x.payload).map(keyOf));
          const local = mergeSnapshot(d[rid], r.body, pendingKeys, heldKeys);
          // Production (29 Nov 2026): the server's Production rows of the day (another inspector's too) are shown; this phone's own rows
          // still waiting to be sent, or held for the regional manager, stay on top (lib/phone/production.mjs mergeProd).
          const pAb = ((setupRef.current && setupRef.current.abattoirs) || []).find((x) => x.abattoir_id === d[rid].abattoir_id) || null;
          local.prod = P.mergeProd(d[rid].prod, P.serverProdValues(r.body, prodDefsRef.current[P.groupOf(pAb)] || null), new Set([...pendingKeys, ...heldKeys]));
          local.server = r.body;
          d[rid] = local;
          return d;
        });
      }
    }
  }, [saveDays]);

  const flush = useCallback(async () => {
    if (flushing.current) return;
    const a = authRef.current; if (!a) return;
    flushing.current = true;
    clearTimeout(timer.current);
    const touched = new Set();
    const stale = new Set();               // days where the server refused something as OUT OF DATE (D2)
    try {
      for (;;) {
        // Only this person's own work goes out with this sign-in (an earlier person's unsent work waits for that person).
        // Fable P2-1: only messages whose save on the phone is CONFIRMED go out (never one whose save is on its way and may still fail).
        const batch = sendableBatch(saveCtx, ownerOf(a));
        if (!batch.length) break;
        batch.forEach((x) => touched.add(x.record_id));
        const now = new Date().toISOString();
        const res = await call('sync', { method: 'POST', token: a.token, body: { device_id: a.device_id, device_time: now, app_version: 'slice1', messages: batch.map(wire) } });
        // The answer is applied to the outbox as it is NOW: answers typed while the call was on its way stay waiting (lib/phone/commit.mjs).
        // Built when the save's turn comes, so a save still on its way before it is never overtaken (Fable P2-2).
        let out = null; let attempts = 0;
        const saved = await commit(() => {
          const r0 = afterSync(obRef.current, batch, res);
          const o = r0.o; out = r0.out; attempts = o.attempts;
          let undone = null;
          if (out.refused && out.refused.length) {      // what the server refused is not shown as done
            const d = { ...daysRef.current };
            let changed = false;
            out.refused.filter((r) => r.reason_code === 'decision_out_of_date').forEach((r) => stale.add(r.record_id));
            // (D2: also a decision the server RECORDED while telling the phone its picture differed, below)
            for (const rid of new Set(out.refused.map((r) => r.record_id))) {
              const nd = undoRefused(d[rid], out.refused.filter((r) => r.record_id === rid));
              if (nd && nd !== d[rid]) { d[rid] = nd; changed = true; }
            }
            if (changed) undone = d;
          }
          for (const r of out.results || []) {          // D2 (13 Nov 2026): a stop recorded on an old picture: the phone looks at the server's answers
            if (r.outcome === 'accepted' && (r.warnings || []).includes('phone_view_differs')) { const m = batch.find((x) => x.message_id === r.message_id); if (m) stale.add(m.record_id); }
          }
          let nd = undone;                              // an answer of this phone the server ACCEPTED is now shown and seen at the number the server gave it
          for (const m of out.results || []) {
            const sent = batch.find((x) => x.message_id === m.message_id);
            if (!sent || sent.type !== 'entry.set' || m.outcome !== 'accepted' || !Number.isInteger(m.chain_seq) || !sent.payload) continue;
            const cur = nd || { ...daysRef.current };
            const ak = `${sent.payload.item_key}#${sent.payload.slot}`;
            if (cur[sent.record_id]) nd = { ...cur, [sent.record_id]: withoutRefusal(noteAccepted(cur[sent.record_id], ak, m.chain_seq), ak) };
          }
          return { outbox: o, days: nd };   // the answer's removal from the outbox and the undoing of what was refused: ONE save (Codex r1 finding 6)
        });
        if (!saved) break;                  // the phone could not save the answer: stop here (the red line shows); the server keeps each message once
        if (out.signIn) { setSignInAgain(true); break; }
        if (out.retry) { timer.current = setTimeout(flush, retryDelay(attempts)); break; }
      }
    } finally { flushing.current = false; }
    if (dayIdRef.current) touched.add(dayIdRef.current);      // the CURRENT day, read through a ref (never a stale copy)
    for (const rid of touched) await refreshServer(rid);
    for (const rid of stale) {                      // D2: after the refusal the phone shows the server's answers (its own unsent ones stay on top)
      await saveDays(() => {
        const cur = daysRef.current[rid];
        if (!cur || !cur.server) return null;
        const pending = obRef.current.items.filter((x) => x.record_id === rid && x.type === 'entry.set');
        return { ...daysRef.current, [rid]: adoptSnapshot(cur, cur.server, pending) };
      });
    }
    const nr = await call('me/notifications', { token: a.token });
    if (nr.status === 200) setNotes(nr.body.notifications);
    if (staffNeedsRefresh(staffRef.current, ownerOf(a), Date.now())) {     // PICKLIST: the list is fetched again with the sync (at most hourly)
      const c = await fetchStaff(a.token, ownerOf(a));
      if (c && authRef.current === a) setStaffList(c);
    }
  }, [commit, refreshServer, saveCtx, saveDays]);

  useEffect(() => { if (unlocked && auth) flush(); }, [unlocked, auth, flush]);

  // ---------- sign-out (28 Nov 2026: inspectors use this page on shared abattoir computers) ----------
  // The safer of the two choices: the sign-out is REFUSED while this person's own work is still waiting to be sent (with signal it first tries
  // to send it). Nothing is ever dropped: the outbox, the days and the forms stay on this computer in every case, as with the PIN lock-out, and
  // another person's unsent work keeps waiting for that person. Then the server ends the pass and its device (auth/logout), and the pass, the
  // PIN, the set-up (the person's name, roles and abattoirs) and the staff list are deleted in ONE step. With no answer from the server the pass
  // is still deleted here (it exists nowhere else, so nobody can use it). Other tabs of this page in the same browser open the sign-in form.
  const [out, setOut] = useState(null);                 // { text, bad } shown under the top line
  const [outBusy, setOutBusy] = useState(false);
  const outBusyRef = useRef(false);
  const signOutCh = useRef(null);
  useEffect(() => {
    let ch = null;
    try { ch = new BroadcastChannel('imi-phone-signout'); ch.onmessage = () => window.location.reload(); } catch { ch = null; }
    signOutCh.current = ch;
    return () => { if (ch) ch.close(); };
  }, []);
  const unsentOwn = useCallback(async (owner) => {
    if (saveRef.current) await saveRef.current.tail;          // a save still on its way is counted too
    let kept = null;
    try { const o = await S.get('outbox'); kept = o ? Outbox.fromJSON(o) : null; } catch { kept = null; }
    const ids = new Set();
    for (const o of [obRef.current, kept]) for (const x of (o && o.items) || []) if (!x.owner || x.owner === owner) ids.add(x.message_id);
    return ids.size;
  }, []);
  const signOut = useCallback(async () => {
    const a = authRef.current;
    if (!a || outBusyRef.current) return;
    outBusyRef.current = true; setOutBusy(true); setOut({ text: 'Signing out...', bad: false });
    try {
      const owner = ownerOf(a);
      let n = await unsentOwn(owner);
      if (n && navigator.onLine) { await flush(); n = await unsentOwn(owner); }
      if (n) {
        setOut({ bad: true, kind: 'unsent', text: n === 1 ? '1 entry is not sent yet. Connect to the internet and wait until it is sent, then sign out.'
          : `${n} entries are not sent yet. Connect to the internet and wait until they are sent, then sign out.` });
        return;
      }
      const r = await call('auth/logout', { method: 'POST', token: a.token, body: {} });
      try { await S.delMany(['auth', 'pin', 'pinFails', 'setup', 'staffList']); } catch {
        setOut({ bad: true, text: 'Signing out FAILED on this computer: your sign-in could not be removed. Close the browser, or ask the regional manager.' });
        return;
      }
      clearTimeout(timer.current);
      authRef.current = null; ownerRef.current = null; abIdsRef.current = []; daysRef.current = {}; dayIdRef.current = null;
      setAuth(null); setHasPin(false); setUnlocked(false); setSignInAgain(false);
      setSetup(null); setStaffList(null); setMe(null); setNotes([]); setOpenDays(null);
      setDays({}); setDayId(null); setView('home'); setSec('preop'); setFh(null);
      setOut({ bad: false, text: r.status === 200 || r.status === 401 ? 'Signed out. Your sign-in, your PIN and your details are no longer on this computer.'
        : 'Signed out on this computer. The server could not be reached, but your sign-in is deleted from this computer, so it cannot be used again.' });
      try { if (signOutCh.current) signOutCh.current.postMessage('signed-out'); } catch { /* no other tab to tell */ }
    } finally { outBusyRef.current = false; setOutBusy(false); }
  }, [unsentOwn, flush]);

  // `change(msg)` returns the NEW days map that goes with this message (the local answer, decision, day ...): it is saved together with the
  // message in one transaction. Without it only the message is saved.
  const enqueue = useCallback(async (type, payload, rid, change, formVersionId) => {
    const who = ownerOf(authRef.current);
    const whoLabel = ownerLabel(authRef.current);
    if (!who) { setSignInAgain(true); return null; }       // fix batch 8 (P2-A): never work with no owner
    const message_id = crypto.randomUUID();
    const entered_at = new Date().toISOString();
    let msg = null;
    // Fable P2-2: the message and its local change are built when this save's turn comes, on top of what the store has confirmed.
    const ok = await commit(() => {
      const d = daysRef.current[rid];
      // "First change wins" (item 13): an answer names the last ledger number this phone saw from the server.
      // The number is the one of THAT answer as the phone showed it (not the newest of the whole day): Codex r1 finding 5.
      const base = type === 'entry.set' && d ? baseFor(d, `${payload.item_key}#${payload.slot}`) : null;
      const r0 = withMessage(obRef.current, { message_id, type, record_id: rid, form_version_id: d ? d.form_version_id : formVersionId,
                             entered_at, base_chain_seq: base, payload }, who, whoLabel);
      msg = r0.item;
      return { outbox: r0.o, days: change ? change(msg) : null };
    });
    if (ok) setTimeout(flush, 0);
    return ok ? msg : null;
  }, [commit, flush]);

  // ---------- the day ----------
  async function openDay(ab, shift) {
    if (tooLong(shift, LIMITS.shift)) return;       // QA defect 1: the server refuses a longer shift name, and with it everything on that day
    const date = SA_DATE.format(new Date());
    const rid = await recordId(ab.abattoir_id, date, shift, browserSha1);
    if (!daysRef.current[rid]) {
      const day0 = { rid, abattoir_id: ab.abattoir_id, abattoir_code: ab.code, chillers: ab.chiller_count, date, shift, form_version_id: form.form_version_id,
                     settings: settingsForNewDay(setup, ab.abattoir_id, form),      // form v2: pinned now; the server's snapshot wins when it comes
                     values: {}, decisions: [], ncs: [], corrections: [], opened_at: new Date().toISOString(), adopted: false, server: null };
      await enqueue('day.open', { abattoir_id: ab.abattoir_id, record_date: date, shift }, rid, () => ({ ...daysRef.current, [rid]: day0 }), form.form_version_id);      // the day and its day.open: ONE save
    }
    setDayId(rid);
    setView('home');
  }

  // D8: join a day the server says is open (yesterday's night shift, or today's, opened by someone else). No day.open is sent:
  // the record exists on the server, and a past date would be refused as "wrong_date" anyway.
  async function joinDay(r) {
    if (!daysRef.current[r.record_id]) {
      const ab = ((setup && setup.abattoirs) || []).find((a) => a.abattoir_id === r.abattoir_id);
      await saveDays(() => {
        if (daysRef.current[r.record_id]) return null;
        return { ...daysRef.current, [r.record_id]: { rid: r.record_id, abattoir_id: r.abattoir_id, abattoir_code: r.abattoir_code, chillers: ab ? ab.chiller_count : 2,
                 date: r.record_date, shift: r.shift, form_version_id: r.form_version_id, settings: r.settings_snapshot ?? null, values: {}, decisions: [], ncs: [], corrections: [],
                 opened_at: new Date().toISOString(), adopted: false, server: null } };
      });
    }
    setDayId(r.record_id);
    setView('home');
    await refreshServer(r.record_id);               // take the shift's answers from the server
  }

  // Every local change below is saved TOGETHER with its outbox message, in one transaction (enqueue's `change`): Codex r1 finding 6.
  async function setVal(key, slot, value) {
    // Codex r2 E: the capture boundary (a second wall behind the input field): a NEW reading with more than 2 decimals is not saved or sent.
    if (value && typeof value.value === 'string' && value.value.trim() !== '' && R.parseReading(value.value)[1] === 'too_many_decimals') return;
    const rid = dayId;
    const k = `${key}#${slot}`;
    await enqueue('entry.set', value === null ? { item_key: key, slot, clear: true } : { item_key: key, slot, ...value }, rid, () => {
      const d = { ...daysRef.current };
      const base = d[rid] ? baseFor(d[rid], k) : null;      // what is kept with the answer until the server answers it
      const values = { ...d[rid].values };
      if (value === null) delete values[k]; else values[k] = value;
      d[rid] = withoutRefusal({ ...d[rid], values, shown: markSeen(d[rid], k, base) }, k);   // QA defect 6: a new try takes the NOT ACCEPTED mark away   // a NEW day object every time, so every screen and rule sees the change
      return d;
    });
  }

  // What is shown about the decision, the instruction, the holds and the resolution comes from the SERVER's latest picture, with this
  // phone's own not-yet-answered actions on top (Codex round 1, finding 4): lib/phone/view.mjs.
  const morning = deriveMorning(day, fh);
  const { decisions, latest, holds, stale, waiting } = morning;
  const closed = !!day && (!!day.closed || !!(day.server && day.server.closed));
  const g = {
    ev, latest, decisions, holds, stale, closed, waiting, needsRes: morning.needsRes, prodLocked: morning.prodLocked,
    canDecide: (v, reasons) => !!ev && !!fh && R.decideCheck(v, reasons, ev) === null && !(v === 'may' && morning.needsRes),
    // QA defect 3: is this message still waiting on the phone (not yet answered by the server)?
    waitingToSend: (id) => !!id && ob.items.some((x) => x.message_id === id),
  };

  const act = {
    setVal,
    decide: async (verdict, reasons) => {
      const at = new Date().toISOString();
      const rid = dayId;
      await enqueue('decision.record', { verdict, reasons, phone_facts_hash: fh }, rid, (m) => {
        const d = { ...daysRef.current };
        // `over`: the decision this one was made against (Codex r2 A: a waiting MAY is shown on top of the server's stop only if it was
        // typed against that very stop).
        const rec = { verdict, reasons, fh, at, message_id: m.message_id, resolution: null, over: latest ? latest.message_id : null };
        // only a MAY is the ONE more decision on a closed Morning (Fable r3 P2-4): a stop after the close is its own line, with no signature
        d[rid] = { ...d[rid], decisions: [...d[rid].decisions, rec], ...(closed && verdict === 'may' ? { redecided: { at, message_id: m.message_id } } : {}) };
        return d;                                    // the ONE more decision on a closed Morning (Louis, 13 Nov 2026): then sign again
      });
    },
    resign: async (png) => {
      const rid = dayId;
      await enqueue('morning.resign', { signature_png: png, facts_hash: fh }, rid, (m) => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid], resigned: { at: new Date().toISOString(), message_id: m.message_id } } }));
    },
    resolve: async (text) => {
      if (!latest) return;
      const rid = dayId;
      await enqueue('resolution.record', { text }, rid, (m) => {
        const day0 = daysRef.current[rid];
        const resolution = { text, at: new Date().toISOString(), message_id: m.message_id };
        // A decision made by someone else (it comes from the server's picture) gets a local note of the resolution typed here, so it shows at once.
        const known = day0.decisions.some((x) => x.message_id === latest.message_id);
        const decisions = known ? day0.decisions.map((x) => (x.message_id === latest.message_id ? { ...x, resolution } : x))
          : [...day0.decisions, { verdict: latest.verdict, reasons: latest.reasons, fh: latest.fh, at: latest.at, message_id: latest.message_id, mirror: true, resolution }];
        return { ...daysRef.current, [rid]: { ...day0, decisions } };
      });
    },
    raiseNc: async (nc) => {
      const rid = dayId;
      const m = await enqueue('nc.raise', nc, rid, (msg) => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        ncs: [...daysRef.current[rid].ncs, { ...nc, message_id: msg.message_id, at: new Date().toISOString(), released: null }] } }));
      // fix batch 6 (Codex r3 P1-2): the Raise screen closes only when the phone saved it; a failed save keeps everything typed
      if (m) back(ncFrom);                           // the Raise screen's own history entry goes with it (QA defect 5)
      return m;
    },
    release: async (nc, reason) => {
      const rid = dayId;
      await enqueue('line.release', { nc_message_id: nc.message_id, reason }, rid, (m) => {
        const day0 = daysRef.current[rid];
        const released = { reason, at: new Date().toISOString(), message_id: m.message_id };
        // A Critical raised by someone else (it comes from the server's picture) gets a local note of the release typed here, so it goes at once.
        const known = day0.ncs.some((n) => n.message_id === nc.message_id);
        const ncs = known ? day0.ncs.map((n) => (n.message_id === nc.message_id ? { ...n, released } : n))
          : [...day0.ncs, { message_id: nc.message_id, level: 'Critical', area: nc.area, description: nc.description, mirror: true, released }];
        return { ...daysRef.current, [rid]: { ...day0, ncs } };
      });
    },
    // Production (build spec 29 Nov 2026): ONE message per row, {"item_key", "slot", "data"} (data null removes the row), saved together
    // with the phone's own copy of the row (day.prod), when it was entered (day.prodAt) and its message number (day.prodMsg: a detained
    // carcass is named by it in the vet's decision while the server has not answered yet). Returns the message (null = not saved).
    setProd: async (item_key, slot, data) => {
      if (!P.isProdKey(item_key) || !Number.isInteger(slot) || slot < 1) return null;
      const rid = dayId;
      const k = `${item_key}#${slot}`;
      const at = new Date().toISOString();
      return enqueue('entry.set', { item_key, slot, data }, rid, (m) => {
        const d = { ...daysRef.current };
        if (!d[rid]) return null;
        const base = baseFor(d[rid], k);
        d[rid] = withoutRefusal({ ...d[rid], prod: { ...(d[rid].prod || {}), [k]: data }, prodAt: { ...(d[rid].prodAt || {}), [k]: at },
                                  prodMsg: { ...(d[rid].prodMsg || {}), [k]: m.message_id }, shown: markSeen(d[rid], k, base) }, k);
        return d;
      });
    },
    // The vet's decision on a detained carcass: the EXISTING vet.marked (R28), entered by the inspector for the vet. Not under the
    // Production lock (R30: vet lines always flow in). info = { slot, outcome, vet_name }, kept to show it until the server's picture has it.
    vetMarked: async (payload, info) => {
      const rid = dayId;
      return enqueue('vet.marked', payload, rid, (m) => (daysRef.current[rid] ? { ...daysRef.current, [rid]: { ...daysRef.current[rid],
        vetMarks: [...(daysRef.current[rid].vetMarks || []), { ...info, message_id: m.message_id, at: new Date().toISOString() }] } } : null));
    },
    // END OF DAY (orchestrator, 29 Nov 2026: the day closes at End of day, as the app): "Submit and close the day" is the EXISTING signed
    // morning.close (signature_png, facts_hash). The other issues are kept on this phone only (closed.other_issues), as the app keeps them.
    // Returns the message (null = not saved).
    close: async (png, otherIssues = null) => {
      const rid = dayId;
      return enqueue('morning.close', { signature_png: png, facts_hash: fh }, rid, (m) => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        closed: { at: new Date().toISOString(), message_id: m.message_id, ...(otherIssues ? { other_issues: otherIssues } : {}) } } }));
    },
    requestCorrection: async (item_key, slot, proposed, reason) => {
      const rid = dayId;
      // QA defect 3: the request keeps its message number, so a refusal by the server is shown on it (never "Sent")
      return enqueue('correction.request', { item_key, slot, proposed, reason }, rid, (m) => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        corrections: [...daysRef.current[rid].corrections, { item_key, slot, proposed, reason, at: new Date().toISOString(), message_id: m.message_id }] } }));
    },
    // form v2 (addendum 08 3.3, 3.5): corrective action and its sign-off; who was told about a notifiable disease; the case numbers.
    // None of them is an answer of the Morning (not in the fingerprint); each goes in the outbox like everything else.
    recordCa: async (item_key, slot, action, person_responsible) => {
      const rid = dayId;
      await enqueue('ca.record', { item_key, slot, action, person_responsible }, rid, (m) => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        cas: { ...(daysRef.current[rid].cas || {}), [`${item_key}#${slot}`]: { message_id: m.message_id, action, person_responsible, at: new Date().toISOString(), signed: null } } } }));
    },
    signCa: async (k, ca, recheck) => {
      const rid = dayId;
      const p = ca.ca_id ? { ca_id: ca.ca_id } : { ca_message_id: ca.message_id };
      if (recheck && recheck.trim()) p.recheck_value = recheck.trim();
      await enqueue('ca.signoff', p, rid, () => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        cas: { ...(daysRef.current[rid].cas || {}), [k]: { ...ca, signed: { at: new Date().toISOString(), recheck_value: p.recheck_value || null, local: true } } } } }));
    },
    notifyDisease: async (payload) => {
      const rid = dayId;
      await enqueue('disease.notify', payload, rid, () => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        diseaseSteps: { ...(daysRef.current[rid].diseaseSteps || {}), [payload.step]: { ...payload, local: true } } } }));
    },
    reportCases: async (payload) => {
      const rid = dayId;
      await enqueue('disease.report', payload, rid, () => ({ ...daysRef.current, [rid]: { ...daysRef.current[rid],
        diseaseReports: [...(daysRef.current[rid].diseaseReports || []), { ...payload, local: true }] } }));
    },
    // 29 Nov 2026 (as the app): once the day is submitted a new non-conformance for it goes through the regional manager; the page says
    // so. The replacement of a CAR the regional manager or the IMI manager withdrew "to be replaced" stays open: it is that correction route.
    openNc: (from, prefill) => {
      if (closed && !(prefill && prefill.replaces_car_ref)) { setNcClosed(true); return; }
      setNcFrom(from); setNcPrefill(prefill || null); nav('nc');
    },
    // Batch A, A3: issue a CAR (needs a connection; the screen offers it only with signal). Sent on the CAR's own day record.
    // fix batch 6 (Codex r3 P1-2): each returns enqueue()'s result (null = the phone could not save), so the form closes only on a save
    ...carActions(enqueue, dayId),
    go: (v) => nav(v),
    sec,
    setSec: (s) => { if (s !== sec) nav('morning', s); },
  };

  // ---------- screens ----------
  if (!boot) return <main className="imi-ph"><p>Opening...</p></main>;
  const lines = statusLines(ob, ownerOf(auth));
  // Production: the day's abattoir as the set-up gives it (tier, lines) and its species group's definition; the words of a Production line
  const pAbattoir = (day && ((setup && setup.abattoirs) || []).find((x) => x.abattoir_id === day.abattoir_id)) || null;
  const pctx = { abattoir: pAbattoir, def: prodDefs[P.groupOf(pAbattoir)] || null };
  const wordsCtx = { def: pctx.def, lines: P.linesOf(pAbattoir) };
  const status = (
    <section data-testid="status" aria-live="polite" className="ph-status">
      {saveError ? <p data-testid="save-error" className="ph-bad">This phone could not save your last change. Do it again; if it keeps happening, phone the regional manager.</p> : null}
      {lines.notSent ? <p data-testid="not-sent" className="ph-bad">{lines.notSent}</p> : null}
      <p data-testid="waiting" className="ph-sync">{lines.waiting}{online ? '' : ' No signal.'}</p>
      {lines.received ? <p data-testid="received" className="ph-sync">{lines.received}</p> : null}
      {lines.held ? <p data-testid="held" className="ph-note">{lines.held}</p> : null}
      {lines.others ? <p data-testid="others" className="ph-alert">{lines.others}</p> : null}
      {day && day.serverChanges && day.serverChanges.length ? (
        <div data-testid="server-changed" role="alert" className="ph-alert" style={{ borderWidth: 3, borderColor: 'var(--no)' }}>
          <b>CHANGED ON THE SERVER</b> (the regional manager settled a clash, or another inspector changed it). The phone now shows what FSA holds:
          <ul>{day.serverChanges.map((c, i) => <li key={i} data-testid="server-changed-line">{answerName(form, c.k, wordsCtx)}: now <b>{answerText(c.to)}</b> (was {answerText(c.from)})</li>)}</ul>
          <Btn testid="server-changed-seen" onClick={() => { const rid = day.rid; saveDays(() => (daysRef.current[rid] ? { ...daysRef.current, [rid]: { ...daysRef.current[rid], serverChanges: [] } } : null)); }}>I have seen this</Btn>
        </div>
      ) : null}
      {ncClosed && closed ? <p data-testid="nc-closed" role="status" className="ph-note">This day was submitted. A non-conformance for it goes through the regional manager.</p> : null}
      {notes.slice(0, 3).map((n, i) => <p key={i} data-testid="notif-line" className="ph-live">{n.text}</p>)}
      {shownNeeds(ob).length ? (
        <div data-testid="needs" className="ph-alert">
          <b>Not accepted:</b>
          <ul>{shownNeeds(ob).map((n, i) => <li key={i} data-testid="needs-line">{needsLine(form, n, wordsCtx)}</li>)}</ul>
          {shownNeeds(ob).some((n) => !n.notSent) ? <Btn testid="needs-clear" onClick={() => commit(() => ({ outbox: clearRead(obRef.current) }))}>I have read these</Btn> : null}
        </div>
      ) : null}
    </section>
  );

  let body;
  if (!auth || signInAgain) body = <SignIn onDone={async (a, typed) => { const su = await S.get('setup'); setSetup(su); setForm(await S.get('form')); setForms((await S.get('forms')) || {}); setStaffList(await S.get('staffList')); setProdDefs((await S.get('prodDefs')) || {}); const a2 = await claimOwn(a, typed); switchPerson(a2, su); setSignInAgain(false); setHasPin(false); setOut(null); }} />;
  else if (!hasPin) body = <PinPad mode="set" onDone={() => { setHasPin(true); setUnlocked(true); }} />;
  else if (!unlocked) body = <PinPad mode="check" onDone={(ok) => { if (ok) setUnlocked(true); else { setAuth(null); setHasPin(false); } }} />;
  else if (!day) body = <OpenDay setup={setup} onOpen={openDay} openDays={openDays} onJoin={joinDay} hhmm={hhmm} />;
  else if (view === 'morning' && !dform) body = <p data-testid="form-missing" className="ph-warnbox">This day was opened on form version {day.server && day.server.form_version_no ? day.server.form_version_no : '?'}, which is not on this phone yet. It is fetched as soon as there is signal.</p>;
  else if (view === 'morning') body = <MorningView day={day} form={dform} g={g} act={act} hhmm={hhmm} />;
  else if (view === 'production') body = <ProductionView day={day} g={g} act={act} hhmm={hhmm} def={pctx.def} abattoir={pctx.abattoir} form={dform} ui={prodUi} setUi={setProdUi}
                                                         vets={P.vetsFor(pctx.abattoir, day.server, staffChoices(staffList, ownerOf(auth), day.abattoir_id, Date.now()))} />;
  else if (view === 'eod' && !dform) body = <p data-testid="form-missing" className="ph-warnbox">This day was opened on form version {day.server && day.server.form_version_no ? day.server.form_version_no : '?'}, which is not on this phone yet. It is fetched as soon as there is signal.</p>;
  else if (view === 'eod') {
    // the app's closeRefusal: the server refused this day's close (the outbox's "Not accepted" line of morning.close, not yet read)
    const refused = shownNeeds(ob).filter((n) => n.message && n.message.type === 'morning.close' && n.message.record_id === day.rid).pop();
    body = <EndOfDayView day={day} form={dform} g={g} act={act} hhmm={hhmm} def={pctx.def} abattoir={pctx.abattoir}
                         closePending={!!(day.closed && g.waitingToSend(day.closed.message_id))}
                         closeRefusal={refused && !day.closed ? (REASON_TEXT[refused.reason_code] || refused.sentence || 'Phone the regional manager.') : null} />;
  }
  else if (view === 'nc') body = <NcView key={ncPrefill ? (ncPrefill.replaces_car_ref || ncPrefill.description || 'prefill') : 'new'} act={act} back={() => back(ncFrom)} recordDate={day?.date} prefill={ncPrefill} staff={staffChoices(staffList, ownerOf(auth), day?.abattoir_id, Date.now())} />;
  else if (view === 'cars') body = <CarsView day={day} act={act} online={online} back={() => back('home')} />;
  else body = <Home day={day} g={g} act={act} hhmm={hhmm} onOtherDay={() => setDayId(null)} />;

  const who = signInAgain ? null : whoOf(auth, setup, me);
  // 28 Nov 2026: a little wider on a computer screen (it was 560 px for a phone; a phone is narrower than either, so it does not change there)
  return (
    <main className="imi-ph">
      <header className="ph-top">
        <h1>IMI Inspector</h1>
        {who ? (
          <div className="ph-top-who">
            <p data-testid="ph-who" className="ph-who">
              <span className="ph-who-lbl">Signed in:</span>
              <b data-testid="ph-who-name">{who.name}</b>
              {who.role ? <span data-testid="ph-who-role" className="ph-role">{who.role}</span> : null}
            </p>
            <Btn testid="ph-signout" className="ph-signout" disabled={outBusy} onClick={signOut}>{outBusy ? 'Signing out...' : 'Sign out'}</Btn>
          </div>
        ) : null}
      </header>
      {out && !(out.kind === 'unsent' && !ob.items.some((x) => !x.owner || x.owner === ownerOf(auth))) ? <p data-testid="ph-signout-msg" role={out.bad ? 'alert' : 'status'} className={out.bad ? 'ph-bad' : 'ph-note'}>{out.text}</p> : null}
      {/* 28 Nov 2026: the development banner is hidden, as on the office website (kept in the page, not shown) */}
      <p data-testid="dev-banner" style={{ display: 'none', background: '#fff3cd', padding: 6 }}>Development: invented data only. Form{dform ? ` version ${dform.version_no}` : ''}: placeholder, not signed off by McAuley.</p>
      {auth && unlocked ? status : null}
      {body}
    </main>
  );
}

// QA defects 6 and 8: a "Not accepted" line in plain words: WHICH answer (by its question on the form) and what to do; no computer words.
// Production (29 Nov 2026): a Production line is named from what it carried ("Line 1 · Cattle, slaughtered: ..."), wordsCtx = { def, lines }.
function needsLine(form, n, wordsCtx) {
  const m = n.message || {};
  const p = m.payload || {};
  const which = m.type === 'entry.set' && p.item_key !== undefined
    ? `${P.isProdKey(p.item_key) ? prodName(p.item_key, p.slot, p.data, wordsCtx) : answerName(form, `${p.item_key}#${p.slot}`)}: ` : '';
  return which + refusalSentence(m.type, n.reason_code, n.sentence, p.item_key);
}

// QA defect 6: the NOT ACCEPTED mark of an answer goes when a new answer for that question is typed or accepted.
function withoutRefusal(day, k) {
  if (!day || !day.refusedEntries || !(k in day.refusedEntries)) return day;
  const refusedEntries = { ...day.refusedEntries };
  delete refusedEntries[k];
  return { ...day, refusedEntries };
}

function OpenDay({ setup, onOpen, openDays, onJoin, hhmm: hm }) {
  const abs = (setup && setup.abattoirs) || [];
  const [ab, setAb] = useState(abs[0] ? abs[0].abattoir_id : '');
  const [shift, setShift] = useState('Shift 1');
  const [shiftMsg, setShiftMsg] = useState('');
  // QA defect 1 (14 Nov 2026): at most 32 characters, the server's limit. A longer name is cut where it is typed, and the box says so.
  const onShift = (v) => {
    if (tooLong(v, LIMITS.shift)) { setShift(clip(v, LIMITS.shift)); setShiftMsg(cutMessage('Shift name', LIMITS.shift)); } else { setShift(v); setShiftMsg(''); }
  };
  const chosen = abs.find((a) => a.abattoir_id === ab);
  return (
    <section data-testid="open-day" className="ph-panel">
      {openDays && openDays.length ? (
        <div data-testid="open-days" style={{ marginBottom: 12 }}>
          <h2>Join the open day</h2>
          <p>Someone already opened {openDays.length === 1 ? 'this day' : 'these days'} at your abattoir. Join it, so everybody works on the same record.</p>
          {openDays.map((r) => (
            <Btn key={r.record_id} testid={`join-${r.record_id}`} className="ph-choice ph-mid" onClick={() => onJoin(r)}>
              Join the open day: {r.abattoir_code}, {r.record_date}, {r.shift}<br /><small>opened by {r.opened_by} at {hm(r.opened_at)}</small>
            </Btn>
          ))}
        </div>
      ) : null}
      <h2>{openDays && openDays.length ? 'Or open a new day' : 'Open today'}</h2>
      {abs.map((a) => <Btn key={a.abattoir_id} testid={`ab-${a.code}`} className="ph-choice" on={a.abattoir_id === ab} onClick={() => setAb(a.abattoir_id)}>{a.code}: {a.name}</Btn>)}
      <Field label="Shift"><input aria-label="Shift" data-testid="shift" style={BIG.input} value={shift} onChange={(e) => onShift(e.target.value)} /></Field>
      {shiftMsg ? <p data-testid="shift-msg" role="status" style={{ color: 'var(--no)', fontWeight: 700 }}>{shiftMsg}</p> : null}
      <Btn testid="open-go" className="ph-primary" disabled={!chosen || !shift.trim()} onClick={() => onOpen(chosen, shift.trim())}>Open the day</Btn>
    </section>
  );
}

function Home({ day, g, act, hhmm: hm, onOtherDay }) {
  // END OF DAY (29 Nov 2026): submitted, or saved and waiting to send (the app's "Saved, waiting to send")
  const closedAt = (day.closed && day.closed.at) || (day.server && day.server.closed_at) || null;
  const eodWaiting = !!(day.closed && g.waitingToSend(day.closed.message_id));
  const morningKeys = Object.keys(day.values).filter((k) => !P.isProdKey(k)).length;      // a Production row is not a Morning answer
  const st = !g.latest ? (morningKeys ? 'In progress' : 'Not started')
    : g.stale ? 'OUT OF DATE: record the decision again' : g.latest.verdict === 'may' ? 'Done: Slaughter MAY commence' : 'Done: Slaughter may NOT commence';
  // Production (build spec 29 Nov 2026; design partState): Locked / Done / In progress / Not started. With no Morning decision yet the
  // line keeps saying so (a warning, not a block).
  const pVals = P.shownValues(day.prod);
  const ps = P.partState(g.prodLocked, pVals, (day.vetMarks || []).length > 0);
  const doneAt = P.completedAt(day);
  const pst = ps === 'locked' ? 'Locked: slaughter may NOT commence. Resolve the problem first.'
    : !g.latest ? 'No decision yet (a warning, not a block)'
      : ps === 'done' ? `Done: completed${doneAt ? ` at ${hm(doneAt)}` : ''}` : ps === 'progress' ? 'In progress' : 'Not started';
  // Louis's phone design (28 Nov 2026), look only: each part is a big light-green card with its status pill, coloured from the same
  // facts as the words above. A short state ("Not started", "In progress") is itself the pill; a longer one is the line under the
  // card's description, with a short pill beside it (aria-hidden: the line says it in full).
  const mLook = !g.latest ? { card: morningKeys ? 'k-progress' : '', state: `ph-pill ${morningKeys ? 'p-progress' : 'p-todo'}` }
    : g.stale ? { card: 'k-progress', state: 'ph-part-s s-no', pill: 'In progress', pillCls: 'p-progress' }
      : g.latest.verdict === 'may' ? { card: 'k-done', state: 'ph-part-s s-yes', pill: 'Done ✓', pillCls: 'p-done' }
        : { card: 'k-progress', state: 'ph-part-s s-no', pill: 'Done ✓', pillCls: 'p-progress' };
  const pLook = ps === 'locked' ? { card: 'k-locked', state: 'ph-part-s s-no', pill: 'Locked', pillCls: 'p-lock' }
    : !g.latest ? { card: ps === 'progress' ? 'k-progress' : '', state: 'ph-part-s s-muted', pill: ps === 'progress' ? 'In progress' : ps === 'done' ? 'Done ✓' : 'Not started', pillCls: ps === 'progress' ? 'p-progress' : ps === 'done' ? 'p-done' : 'p-todo' }
      : ps === 'done' ? { card: 'k-done', state: 'ph-part-s s-yes', pill: 'Done ✓', pillCls: 'p-done' }
        : ps === 'progress' ? { card: 'k-progress', state: 'ph-pill p-progress' } : { card: '', state: 'ph-pill p-todo' };
  const pill = (l) => (l.pill ? <span className={`ph-pill ${l.pillCls}`} aria-hidden="true">{l.pill}</span> : null);
  return (
    <section data-testid="home">
      <p data-testid="day-line" className="ph-strip">{day.abattoir_code}, {day.date}, {day.shift}</p>
      {g.closed ? <p data-testid="home-submitted" className="ph-ok">{eodWaiting ? `Saved, waiting to send${closedAt ? ` (signed at ${hm(closedAt)})` : ''}. The day is submitted once FSA accepts it.`
        : `Submitted${closedAt ? ` at ${hm(closedAt)}` : ''}. A correction goes through the regional manager.`}</p> : null}
      {g.holds.length ? <p data-testid="line-stopped" className="ph-bad" style={{ fontWeight: 400 }}><b>CRITICAL non-conformance open ({g.holds.length})</b>: {g.holds.every((h) => h.fromServer) ? 'recorded and received by FSA.' : 'recorded; not yet received by FSA (it goes when there is signal).'} It locks nothing and nothing waits for it: the call to stop the line is the inspector&apos;s and the vet&apos;s.</p> : null}
      <Btn testid="part-morning" className={`ph-part ${mLook.card}`} onClick={() => act.go('morning')}>
        <span className="ph-part-t">MORNING</span>
        <span className="ph-part-d">Pre-operational inspection and ante-mortem. Ends with: slaughter may, or may not, commence.</span>
        <small data-testid="part-morning-state" className={mLook.state}>{st}</small>{pill(mLook)}
      </Btn>
      <Btn testid="part-production" className={`ph-part ${pLook.card}`} onClick={() => act.go('production')}>
        <span className="ph-part-t">PRODUCTION</span>
        <span className="ph-part-d">Counts and condemnations, stun-to-bleed and bleeding times, checks, detained for the vet, notifiable disease.</span>
        <small data-testid="part-production-state" className={pLook.state}>{pst}</small>{pill(pLook)}
      </Btn>
      <Btn testid="part-eod" className={`ph-part ${g.closed ? 'k-done' : ''}`} onClick={() => act.go('eod')}>
        <span className="ph-part-t">END OF DAY</span>
        <span className="ph-part-d">Summary, other issues, sign and submit.</span>
        {g.closed ? (<><small data-testid="part-eod-state" className="ph-part-s s-yes">{eodWaiting ? 'Saved, waiting to send' : `Submitted${closedAt ? ` at ${hm(closedAt)}` : ''}`}</small>
          <span className="ph-pill p-done" aria-hidden="true">Done ✓</span></>)
          : <small data-testid="part-eod-state" className="ph-pill p-todo">Not started</small>}
      </Btn>
      <Btn testid="raise-nc-home" className="ph-nc ph-wide" onClick={() => act.openNc('home')}>Raise non-conformance</Btn>
      <Btn testid="cars-home" className="ph-mid ph-wide" onClick={() => act.go('cars')}>CARs ({(day.server && day.server.cars ? day.server.cars.length : 0)})</Btn>
      {(() => { const f = (day.server && day.server.follow_up && day.server.follow_up.cars) || []; const due = f.filter((c) => (c.flags || []).includes('not_issued_reminder')); const od = f.filter((c) => (c.flags || []).includes('overdue'));
        return due.length || od.length ? <p data-testid="car-reminder" className="ph-alert">{due.length ? `Issue ${due.length} CAR(s) raised on an earlier day. ` : ''}{od.length ? `${od.length} CAR(s) overdue.` : ''} See CARs.</p> : null; })()}
      <Btn testid="other-day" className="ph-wide" onClick={onOtherDay}>Another day or shift</Btn>
      {g.waiting && g.waiting.length ? <p data-testid="home-waiting-decision" className="ph-alert">WAITING, not received by FSA: your &quot;Slaughter MAY commence&quot; of {hm(g.waiting[0].at)}. The server holds &quot;may NOT commence&quot;: that is the instruction now.</p> : null}
      {g.latest ? <p data-testid="home-decision" className={g.latest.verdict === 'may' ? 'ph-ok' : 'ph-alert'}>{g.latest.verdict === 'may' ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} at {hm(g.latest.at)}</p> : null}
    </section>
  );
}
