// The day record's number, made the same way as the server (backend/ledger/ids.py): UUIDv5 of "abattoir|date|shift".
// sha1 is passed in (the browser's crypto.subtle, or Node's crypto in tests): bytes -> Uint8Array(20).
export const RECORD_NAMESPACE = '6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d';

const hexToBytes = (h) => Uint8Array.from(h.replace(/-/g, '').match(/../g).map((x) => parseInt(x, 16)));
const toHex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');

export async function uuid5(namespace, name, sha1) {
  const ns = hexToBytes(namespace);
  const nm = new TextEncoder().encode(name);
  const buf = new Uint8Array(ns.length + nm.length);
  buf.set(ns); buf.set(nm, ns.length);
  const h = (await sha1(buf)).slice(0, 16);
  h[6] = (h[6] & 0x0f) | 0x50;
  h[8] = (h[8] & 0x3f) | 0x80;
  const x = toHex(h);
  return `${x.slice(0, 8)}-${x.slice(8, 12)}-${x.slice(12, 16)}-${x.slice(16, 20)}-${x.slice(20)}`;
}

export function recordId(abattoirId, date, shift, sha1) {
  return uuid5(RECORD_NAMESPACE, `${abattoirId}|${date}|${shift}`, sha1);
}

export async function browserSha1(bytes) {
  return new Uint8Array(await crypto.subtle.digest('SHA-1', bytes));
}
