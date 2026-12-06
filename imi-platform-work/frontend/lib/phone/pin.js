// The PIN is checked ON THE PHONE ONLY and is never sent to the server (design 2.2). Stored as a salted PBKDF2 hash.
const ITER = 150000;
const enc = (s) => new TextEncoder().encode(s);
const hex = (b) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, '0')).join('');

async function derive(pin, saltHex) {
  const salt = Uint8Array.from(saltHex.match(/../g).map((x) => parseInt(x, 16)));
  const key = await crypto.subtle.importKey('raw', enc(pin), 'PBKDF2', false, ['deriveBits']);
  return hex(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: ITER }, key, 256));
}

export const PIN_RE = /^\d{4,6}$/;
export const MAX_PIN_FAILS = 5;

export async function makePin(pin) {
  const salt = hex(crypto.getRandomValues(new Uint8Array(16)));
  return { salt, hash: await derive(pin, salt), iter: ITER };
}

export async function checkPin(pin, stored) {
  return !!stored && (await derive(pin, stored.salt)) === stored.hash;
}
