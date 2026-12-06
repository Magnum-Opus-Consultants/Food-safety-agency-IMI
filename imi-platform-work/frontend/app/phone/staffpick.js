'use client';
// Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes"): on the Raise screen, when the recipient is "FSA staff", the inspector picks the
// person from his abattoir's list of FSA people (inspectors and vets with a login). Picking links the CAR to the person (recipient_person),
// so Louis's protections for FSA staff work. The typed role or name stays as the fallback and says it is NOT linked to a person.
// The list comes from the phone's own store (lib/phone/staff.mjs), so a CAR can be raised with no signal.
import { useId } from 'react';
import { STAFF_LIST_STALE_DAYS, pickPerson, roleWords } from '../../lib/phone/staff.mjs';

const LABEL = { display: 'block', fontSize: 14, fontWeight: 600, marginTop: 8 };
const INPUT = { display: 'block', width: '100%', boxSizing: 'border-box', minHeight: 48, margin: '4px 0' };     // the rest of the look: phone.css
const NOTE = { background: 'var(--warn-soft)', color: 'var(--warn)', padding: '8px 12px', borderRadius: 10, fontWeight: 600 };
const NOT_LINKED = 'Type the role or name below: the CAR will NOT be linked to a person.';

export function StaffPick({ staff, d, setD }) {
  const pickId = useId();
  const typedId = useId();
  const s = staff || { state: 'missing', people: [] };
  const chosen = d.recipient_person_id ? s.people.find((p) => p.person_id === d.recipient_person_id) : null;
  return (
    <div data-testid="nc-staff">
      {s.state === 'ok' ? (
        <div>
          <label htmlFor={pickId} style={LABEL}>FSA staff member (from this abattoir&apos;s list)</label>
          <select id={pickId} data-testid="nc-staff-pick" style={INPUT} value={chosen ? chosen.person_id : ''}
                  onChange={(e) => setD(pickPerson(d, e.target.value))}>
            <option value="">Not on the list: type the role or name below</option>
            {s.people.map((p) => <option key={p.person_id} value={p.person_id}>{`${p.display_name} (${roleWords(p.role)})`}</option>)}
          </select>
          {chosen ? <p data-testid="nc-staff-linked">The CAR is linked to {chosen.display_name}.</p> : null}
        </div>
      ) : (
        <p data-testid={`nc-staff-${s.state}`} role="status" style={NOTE}>
          {s.state === 'stale' ? `The list of FSA people on this phone is older than ${STAFF_LIST_STALE_DAYS} days, so it is not offered. It is fetched again when the phone has signal. `
            : s.state === 'empty' ? 'No other FSA inspector or vet with a login is listed for this abattoir. '
              : 'The list of FSA people for this abattoir is not on this phone yet (it comes when the phone has signal). '}
          {NOT_LINKED}
        </p>
      )}
      {chosen ? null : (
        <div>
          <label htmlFor={typedId} style={LABEL}>{s.state === 'ok' ? 'Or type the role or name (not linked to a person)' : 'Recipient: role or name (not linked to a person)'}</label>
          <input id={typedId} aria-label="Recipient" data-testid="nc-recipient" style={INPUT} maxLength={200} value={d.recipient}
                 onChange={(e) => setD({ ...d, recipient: e.target.value })} />
        </div>
      )}
    </div>
  );
}
