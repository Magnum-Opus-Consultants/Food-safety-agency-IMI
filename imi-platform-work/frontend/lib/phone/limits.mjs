// The longest text the server accepts in each box (backend/ledger/sync.py: text(..., limit) and the database columns). The phone enforces
// the SAME limits where the person types (QA report of fix-codex-r2, 14 Nov 2026, defects 1 and 6), so nothing is recorded on the phone
// that the server will refuse. Lengths are counted the way the server counts them: in characters (code points), not in UTF-16 units.
// tests-repo/phone-limits.test.js checks these numbers against the server's code.
export const LIMITS = {
  shift: 32,        // day.open shift (DailyRecord.shift, max_length 32)
  number: 20,       // the sterilizer / hand-wash basin number
  value: 40,        // a typed reading
  lot: 40,          // each box of an ante-mortem lot (its name and its counts)
  disease: 100,     // the name of a notifiable disease typed under "Other"
  text: 4000,       // reasons, resolution, description, immediate action, correction reason
  // form v2 boxes (integration, 14 Nov 2026: the same rule reaches the boxes form v2 added on the other branch)
  lotSpeciesOther: 60,   // the lot's "Other" species (sync.py LOT_V2_LIMITS; last kill "lk" takes LIMITS.lot)
  lotDefects: 1000,      // the lot's description of defects
  lotAction: 1000,       // the lot's action taken
  caAction: 2000,        // corrective action taken (corrective.py)
  caPerson: 120,         // the person responsible (a role or short name only)
  caseShort: 40,         // the case numbers' species and lot (disease.py)
  caseLong: 2000,        // the case numbers' clinical signs and action taken
  // Production (build spec 29 Nov 2026): prod.detained "text limits as the NC fields": the carcass number as a short reference (the paper
  // CAR number's 40), the reason as an NC description (4 000); the vet's portion as vet.py takes it (200)
  carcassNo: 40,
  detainReason: 4000,
  vetPortion: 200,
};

export const textLength = (s) => [...String(s ?? '')].length;
export const tooLong = (s, max) => textLength(s) > max;
export const clip = (s, max) => [...String(s ?? '')].slice(0, max).join('');

// What the box says when it cut what was typed (or pasted) to the limit.
export const cutMessage = (what, max) => `${what}: at most ${max} characters. What you typed was cut to ${max}; check it.`;

// Fix batch 4 (19 Nov 2026), item 5c (Fable 17 Nov 2026, P3-8): one message may be at most 8 000 characters (backend/ledger/sync.py: the
// whole message as compact JSON, counted in characters). Two text boxes of 4 000 each can pass that, and the server then refused the whole
// message (413), so the phone set it aside and it never arrived. The phone now measures the message as the server does, with the largest
// envelope the phone can send (every optional key filled), and does not save one that is too big.
export const MESSAGE_MAX = 8000;
const UUID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
export function messageOverBy(type, payload) {
  const m = { base_chain_seq: 2147483647, entered_at: '2026-01-01T00:00:00.000+02:00', form_version_id: UUID, message_id: UUID, payload,
    prev_message_id: UUID, record_id: UUID, type, urgent: false };
  return textLength(JSON.stringify(m)) - MESSAGE_MAX;
}
export const messageTooBig = (type, payload) => messageOverBy(type, payload) > 0;
export const tooBigWords = (what, over) => `${what} are too long together for one message: shorten them by at least ${over} characters.`;
