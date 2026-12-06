'use client';
// Office website tab "Access" (under More): Louis's design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: renderAccess),
// with the order Louis set on 7 Nov 2026: the NEO on top, then the PEOs of the 9 provinces, FSA head office, the IMI manager, the
// regional managers, then the inspectors and examiners by province, and industry. Each row keeps the design's words (Sees, Can do) and
// shows what the SERVER's role table really allows that role (GET office/designations/access: people.AppRole and RolePermission; no row,
// no access), in plain words, and how many people hold the role now.
import { useEffect, useState } from 'react';
import { api } from '../../../lib/web-api';

const PEO_DO = 'View records, Schedules, staffing, designations and non-compliances FSA shares; receives FSA\'s designation applications for the province; no evaluations';
const FIELD_DO = 'Daily records, non-compliances, photos and voice notes from the phone (the quarterly evaluation is done by the regional manager or the Department)';

// the role table's permissions in plain words (a permission not listed here is shown by its own name)
const PERM_WORDS = {
  'access.read': 'see this Access page', 'accounts.read': 'see the accounts', 'accounts.manage': 'manage accounts (set-up codes, switch off and on)',
  'alert.read': 'see alerts', 'alert.ack': 'acknowledge alerts', 'classification.read': 'see classification and APS',
  'classification.write': 'record classification and APS', 'classification.evaluations.read': 'see classifier evaluations',
  'compliance.read': 'see the compliance texts', 'conflict.settle': 'settle conflicting entries', 'correction.decide': 'decide corrections to daily records',
  'designations.read': 'see staffing and designations', 'designations.act': 'act on designations (pack, mail, file, copies, reminders)',
  'evaluation.read': 'see evaluations', 'evaluation.write': 'record evaluations', 'form.read': 'read the forms', 'has.read': 'see HAS audits',
  'has.write': 'record HAS audits', 'health.read': 'see system health', 'layouts.read': 'see report layouts', 'ledger.read': 'read the record history',
  'nc.close_no_reply': 'close a CAR with no reply', 'nc.correct_24h': 'correct a CAR\'s wording within the window', 'nc.due_change': 'change a CAR\'s due date',
  'nc.industry_reply': 'answer own corrective actions', 'nc.review': 'review corrective actions', 'nc.withdraw': 'withdraw a CAR',
  'notes.read': 'read Your input', 'notes.write': 'write in Your input', 'questions.read': 'see the open questions', 'record.read': 'read daily records',
  'record.read.own': 'read own daily records', 'register.read': 'see the abattoir register', 'report.read': 'see and download reports',
  'setup.read': 'read the set-up (abattoirs, lines, people)', 'site.settings.write': 'set an abattoir\'s reading numbers',
  'staff.daily.read': 'see who completed the daily record', 'staff.daily.act': 'record the action on a missed daily record',
  'sync.morning': 'send the day\'s record from the phone', 'texts.manage': 'manage the compliance texts', 'vet.confirm': 'confirm detained carcasses',
  'vet.decide': 'decide on detained carcasses', 'vet.nc_check': 'check corrective actions as the vet', 'visits.read': 'see visits and the on-duty card',
  'visits.write': 'record visits', 'visits.approve': 'approve a change to a locked visit',
};

function RoleTable({ role }) {
  if (!role) return <div className="small" data-testid="access-real">Not in the server&apos;s role table yet: no access.</div>;
  const words = role.permissions.map((p) => PERM_WORDS[p] || p);
  return (
    <details className="small" data-testid="access-real" style={{ marginTop: 4 }}>
      <summary>Role table <b>{role.code}</b> ({role.label}) · {role.holders} {role.holders === 1 ? 'account' : 'accounts'} now</summary>
      {words.length ? words.join('; ') : 'no permission (no access)'}.
    </details>
  );
}

export default function AccessPage() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    (async () => {
      let r = await api('office/designations/access');
      if (r.status >= 500) { await new Promise((ok) => setTimeout(ok, 2500)); r = await api('office/designations/access'); }   // once more, never polled
      if (r.status === 200) setData(r.data); else setErr(`The server answered ${r.status}.`);
    })();
  }, []);
  if (err) return <div className="card" data-testid="page-access"><h2>Access</h2><div className="note">{err}</div></div>;
  if (!data) return <div data-testid="page-access"><h2>Access</h2><p className="sub">Loading...</p></div>;

  const R = Object.fromEntries(data.roles.map((r) => [r.code, r]));
  const regions = R.rm ? R.rm.provinces : [];
  // rows: [role code, the province the row is for (or ''), Role, Sees, Can do]
  const groups = [
    ['The Department: national executive officer', [['neo', '', 'NEO: National Executive Officer', 'Whole country: all 9 provinces, read-only', 'National overview by province, then the same province detail; Schedules 8 and 9, non-compliances, staffing, designations and the national report as FSA shares them; no FSA internal evaluations (proposed, to be confirmed)']]],
    ['The Department: the 9 provincial executive officers (PEOs)', data.provinces.map((pv) => ['peo', pv, `PEO: ${pv}`, `Own province (${pv}), read-only`, PEO_DO])],
    ['FSA', [
      ['ho', '', 'FSA head office', 'Whole country', 'Morning report, all reports, chase missing records, user management; receives what regional managers escalate after two missed days in a row'],
      ['ceo', '', 'Chief executive officer', 'Whole country', 'Sees everything and manages every account; decides nothing operational until Louis rules otherwise'],
      ['imi_manager', '', 'IMI manager', 'Whole country, every region', "Oversees the regional managers and the morning report; sees every inspector's daily completion and the evaluations; follows up what is escalated (proposed, to be confirmed)"],
      ['rm', '', 'Regional manager', `Own region${regions.length ? ` (now: ${regions.join(', ')})` : ''}`, 'Checks the daily record list after 10:00 and records the action; reviews, raises and closes corrective actions; evaluates inspectors; signs off monthly reports; escalates two missed days in a row to head office'],
      ['arm', '', 'Assistant regional manager', 'Own region', 'Works with the regional manager: daily record list, corrective actions, visits (may submit a visit alone; only the regional manager approves a change afterwards)'],
      ['caretaker', '', 'Caretaker', 'System health only', 'Sees whether the platform is running; no records'],
    ]],
    ['Inspectors and examiners, by province', [
      ...data.provinces.map((pv) => ['inspector', pv, `Inspectors and examiners: ${pv}`, 'Own abattoir only', FIELD_DO]),
      ['veterinarian', '', 'Veterinarians (contracted)', 'Own abattoirs only', "Detained carcasses: confirm the inspector's entry or record own decision; the abattoir's records and non-compliances"],
    ]],
    ['Industry', [
      ['industry', '', 'Industry (abattoir)', 'Own abattoir only', 'View own records and Schedules; answer own corrective actions'],
      ['abattoir_manager', '', 'Abattoir manager', 'Own abattoir only', 'Not switched on yet'],
    ]],
  ];
  const shown = new Set(groups.flatMap((g) => g[1].map((r) => r[0])));
  const others = data.roles.filter((r) => !shown.has(r.code));
  if (others.length) groups.push(['Other roles in the role table', others.map((r) => [r.code, '', r.label, '-', '-'])]);

  const isMe = (r) => data.mine.some((m) => m.role === r[0] && (!r[1] || m.province === r[1]));
  const told = new Set();        // a role in several province rows: its role table is shown once, on its first row
  const row = (r, i) => {
    const me1 = isMe(r);
    const role = R[r[0]];
    const first = !told.has(r[0]);
    told.add(r[0]);
    const here = r[1] && role ? (role.by_province[r[1]] || 0) : null;
    return (
      <tr key={`${r[0]}-${r[1]}-${i}`} style={me1 ? { background: 'var(--brand-soft)' } : undefined} data-role={r[0]}>
        <td><b>{r[2]}</b>{me1 ? <> <span className="pill brand">you are signed in as this</span></> : null}</td>
        <td>{r[3]}</td>
        <td>{r[4]}{first ? <RoleTable role={role} /> : null}
          {r[1] && role ? <div className="small">{here ? `${here} ${here === 1 ? 'account' : 'accounts'} in ${r[1]}.` : `No account holds this role in ${r[1]} yet.`}{first ? '' : ' Same role table as above.'}</div> : null}</td>
      </tr>
    );
  };
  return (
    <div data-testid="page-access">
      <h2>Access</h2>
      <p className="sub">Who can see and do what, from the national executive officer down to the inspectors. A proposed starting point, to be corrected. Each row also shows what the server&apos;s own role table allows that role today: no row, no access.</p>
      <div className="card scroll" style={{ padding: 0 }}>
        <table data-testid="access-table"><tbody>
          <tr><th>Role</th><th>Sees</th><th>Can do</th></tr>
          {groups.map((g) => [
            <tr className="grp" data-grp key={`g-${g[0]}`}><td colSpan={3} style={{ background: 'var(--chip)', fontWeight: 700 }}>{g[0]}</td></tr>,
            ...g[1].map(row),
          ])}
        </tbody></table>
      </div>
      <div className="grid g2">
        <div className="card"><h3>Working with poor signal</h3><p>The phone keeps the day&apos;s record and sends it when the connection returns.</p></div>
        <div className="card"><h3>Privacy (POPIA)</h3><p>Personal information about inspectors is private; access is by role. Records are kept 5 years (Louis&apos;s decision). A signed Information Officer document is still needed.</p></div>
      </div>
    </div>
  );
}
