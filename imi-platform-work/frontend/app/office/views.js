// The tabs and the roles of Louis's office website design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: PAGES and ROLES),
// word for word. In the design a "Viewing as" box switches the role for the demo; here the role is the signed-in person's own.

export const PAGES = [
  { id: 'morning', label: 'National morning view' },
  { id: 'abattoirs', label: 'Abattoirs' },
  { id: 'daily', label: 'Daily records' },
  { id: 'visits', label: 'My visits' },
  { id: 'sched', label: 'Schedule 8 and 9' },
  { id: 'nc', label: 'Non-compliances' },
  { id: 'evals', label: 'Evaluations' },
  { id: 'people', label: 'People and designations' },
  { id: 'reports', label: 'Reports' },
  { id: 'input', label: 'Your input' },
  { id: 'compliance', label: 'Compliance' },
  { id: 'has', label: 'Hygiene (HAS)', more: true },
  { id: 'classify', label: 'Classification and APS', more: true },
  { id: 'layouts', label: 'Report layouts', more: true },
  { id: 'access', label: 'Access', more: true },
  { id: 'questions', label: 'Questions', more: true },
];

export const PROVINCES = ['Eastern Cape', 'Free State', 'Gauteng', 'KwaZulu-Natal', 'Limpopo', 'Mpumalanga', 'North West', 'Northern Cape', 'Western Cape'];

// The design's ROLES (name, read-only, hidden tabs, the note under the tabs). provinces / own come from the person's assignments.
const OUTSIDE_HIDE = ['evals', 'input', 'layouts', 'questions', 'visits'];
export const ROLE_VIEWS = {
  ho: { name: 'FSA head office', readOnly: false, hide: [],
    note: () => 'FSA head office sees every province, every abattoir (FSA clients and others on the register), every person and every evaluation.' },
  rm: { name: 'Regional manager', readOnly: false, hide: ['questions'],
    note: (v) => `Regional manager: only ${listWords(v.provinces)}. Can raise and close corrective actions in the region.` },
  peo: { name: 'PEO / Department', readOnly: true, hide: OUTSIDE_HIDE,
    note: (v) => `PEO / Department (${listWords(v.provinces)}): READ-ONLY. Sees its province's records, non-compliances, staffing and designations. FSA's internal evaluations are not shown. A national Department user would see all provinces, also read-only.` },
  dept: { name: 'NEO (National Executive Officer)', readOnly: true, hide: OUTSIDE_HIDE,
    note: () => 'NEO (National Executive Officer): READ-ONLY. Sees all 9 provinces at once, with Schedule 8 (red meat) and Schedule 9 (poultry) kept apart and every species on its own line. Choose one province to see that province\'s detail. FSA\'s internal evaluations are not shown.' },
  ind: { name: 'Industry', readOnly: false, hide: OUTSIDE_HIDE,
    note: (v) => `Industry (${v.ownName || v.own || 'its abattoir'}): sees ONLY its own abattoir. Can answer its own corrective actions. No other abattoir, no evaluations, no FSA commercial flags.` },
  // Not a role of the design: a vet of the abattoir sees its abattoirs' records, non-compliances and detained carcasses.
  vet: { name: 'Veterinarian', readOnly: false, hide: [...OUTSIDE_HIDE, 'people', 'access'],
    note: (v) => `Veterinarian: the abattoirs you are the vet of (${listWords(v.abattoirs)}): their records, non-compliances and detained carcasses.` },
};

function listWords(xs) {
  const a = (xs || []).filter(Boolean);
  if (!a.length) return 'none';
  return a.length === 1 ? a[0] : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
}

// The view of the signed-in person: the widest of his roles wins (head office over regional manager over the outside roles).
export function viewOf(me) {
  const as = (me && me.assignments) || [];
  const has = (r) => as.some((a) => a.role === r);
  const values = (roles) => [...new Set(as.filter((a) => roles.includes(a.role)).map((a) => a.scope_value).filter(Boolean))];
  let key = null; let provinces = null; let own = null; let abattoirs = null;
  if (has('ceo') || has('imi_manager') || has('ho')) key = 'ho';
  else if (has('rm') || has('arm')) { key = 'rm'; provinces = values(['rm', 'arm']); }
  else if (has('neo')) key = 'dept';
  else if (has('peo')) { key = 'peo'; provinces = values(['peo']); }
  else if (has('industry')) { key = 'ind'; own = values(['industry'])[0] || null; abattoirs = own ? [own] : []; }
  else if (has('veterinarian')) { key = 'vet'; abattoirs = values(['veterinarian']); }
  if (!key) return null;                                  // an inspector only: his work is in the app (or /phone)
  const r = ROLE_VIEWS[key];
  const v = { key, name: r.name, readOnly: r.readOnly, hide: r.hide, provinces, own, abattoirs };
  return { ...v, note: r.note(v) };
}

export const locked = (view, id) => !!view && view.hide.includes(id);
