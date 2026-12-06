// Port of frontend/lib/phone/pin.js and the PinPad of frontend/app/phone/page.js.
// The PIN is checked ON THE DEVICE ONLY and is never sent to the server (design 2.2). It is stored as a salted
// PBKDF2-HMAC-SHA256 hash (16 random salt bytes, 150 000 iterations, 32-byte key, all hex) - byte-for-byte what pin.js makes.
//
// Too many wrong PINs (MAX_PIN_FAILS = 5), as page.js does: the PIN is deleted and the person must SIGN IN AGAIN (needs signal).
// page.js also deletes the kept sign-in ('auth') and the staff picklist ('staffList'); the outbox and the days are KEPT. Those live
// in the sync agent's storage, so this service calls [onLockout] for them (wire it to a sign-out that keeps outbox and days).
import 'dart:convert';
import 'dart:isolate';
import 'dart:math';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';

import '../core/services.dart';
import 'kv_store.dart';

/// 4 to 6 digits (pin.js PIN_RE).
final RegExp pinRe = RegExp(r'^\d{4,6}$');

/// pin.js MAX_PIN_FAILS.
const int maxPinFails = 5;

/// pin.js ITER.
const int pinIterations = 150000;

String _hex(List<int> b) => b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();

Uint8List _unhex(String h) {
  final out = Uint8List(h.length ~/ 2);
  for (var i = 0; i < out.length; i++) {
    out[i] = int.parse(h.substring(i * 2, i * 2 + 2), radix: 16);
  }
  return out;
}

/// PBKDF2-HMAC-SHA256 with a 32-byte output (one block), as crypto.subtle.deriveBits(..., 256) in pin.js. Returns hex.
String pbkdf2Sha256Hex(String pin, String saltHex, int iterations) {
  final hmac = Hmac(sha256, utf8.encode(pin));
  final salt = _unhex(saltHex);
  final first = Uint8List(salt.length + 4)
    ..setAll(0, salt)
    ..[salt.length + 3] = 1; // INT(1), big-endian
  var u = hmac.convert(first).bytes;
  final t = Uint8List.fromList(u);
  for (var i = 1; i < iterations; i++) {
    u = hmac.convert(u).bytes;
    for (var j = 0; j < t.length; j++) {
      t[j] ^= u[j];
    }
  }
  return _hex(t);
}

/// What is stored for a PIN: { salt, hash, iter } (the same shape pin.js stores).
class PinRecord {
  final String salt;
  final String hash;
  final int iter;
  const PinRecord({required this.salt, required this.hash, required this.iter});
  Map<String, dynamic> toJson() => {'salt': salt, 'hash': hash, 'iter': iter};
  static PinRecord? fromJson(String? s) {
    if (s == null) return null;
    try {
      final m = jsonDecode(s) as Map<String, dynamic>;
      return PinRecord(salt: m['salt'] as String, hash: m['hash'] as String, iter: (m['iter'] as num?)?.toInt() ?? pinIterations);
    } catch (_) {
      return null;
    }
  }
}

String _newSaltHex() {
  final r = Random.secure();
  return _hex(List<int>.generate(16, (_) => r.nextInt(256)));
}

/// pin.js makePin.
Future<PinRecord> makePin(String pin, {int iterations = pinIterations}) async {
  final salt = _newSaltHex();
  final hash = await _derive(pin, salt, iterations);
  return PinRecord(salt: salt, hash: hash, iter: iterations);
}

/// pin.js checkPin: false with nothing stored.
Future<bool> checkPinRecord(String pin, PinRecord? stored) async {
  if (stored == null) return false;
  final h = await _derive(pin, stored.salt, stored.iter);
  return _constEq(h, stored.hash);
}

bool _constEq(String a, String b) {
  if (a.length != b.length) return false;
  var d = 0;
  for (var i = 0; i < a.length; i++) {
    d |= a.codeUnitAt(i) ^ b.codeUnitAt(i);
  }
  return d == 0;
}

// The slow hash runs off the UI thread.
Future<String> _derive(String pin, String salt, int iter) => Isolate.run(() => pbkdf2Sha256Hex(pin, salt, iter));

class PinServiceImpl implements PinService {
  final SecurityStore store;

  /// Called once when [maxPinFails] wrong PINs are reached, after the PIN is deleted. The app must clear the kept sign-in and the
  /// staff picklist (keep outbox and days) so the sign-in screen comes next, as page.js does.
  final Future<void> Function(String ownerKey)? onLockout;

  /// Iterations for NEW PINs (tests may lower it; a stored PIN is always checked with its own stored count).
  final int iterations;

  PinServiceImpl({SecurityStore? store, this.onLockout, this.iterations = pinIterations}) : store = store ?? SecureSecurityStore();

  static String _pinKey(String owner) => 'sec.pin.$owner';
  static String _failsKey(String owner) => 'sec.pinFails.$owner';

  Future<int> _fails(String owner) async => int.tryParse(await store.get(_failsKey(owner)) ?? '') ?? 0;

  @override
  Future<bool> hasPin(String ownerKey) async => PinRecord.fromJson(await store.get(_pinKey(ownerKey))) != null;

  @override
  Future<void> setPin(String ownerKey, String pin) async {
    if (!pinRe.hasMatch(pin)) throw ImiException('pin_format', 'Use 4 to 6 digits.');
    final rec = await makePin(pin, iterations: iterations);
    await store.put(_pinKey(ownerKey), jsonEncode(rec.toJson()));
    await store.put(_failsKey(ownerKey), '0');
  }

  @override
  Future<bool> checkPin(String ownerKey, String pin) async {
    // The PIN record and the fail count are read together (two secure-storage reads at once, not one after the other).
    final got = await Future.wait([store.get(_pinKey(ownerKey)), store.get(_failsKey(ownerKey))]);
    final failsText = got[1];
    final ok = await checkPinRecord(pin, PinRecord.fromJson(got[0]));
    if (ok) {
      if (failsText != '0') await store.put(_failsKey(ownerKey), '0'); // already 0: nothing to write (a Keystore write is slow)
      return true;
    }
    final n = (int.tryParse(failsText ?? '') ?? 0) + 1;
    await store.put(_failsKey(ownerKey), '$n');
    if (n >= maxPinFails) {
      await store.remove(_pinKey(ownerKey));
      if (onLockout != null) await onLockout!(ownerKey);
    }
    return false;
  }

  @override
  Future<int> failsLeft(String ownerKey) async => max(0, maxPinFails - await _fails(ownerKey));

  /// Deletes the PIN and the fail count (e.g. after a fresh sign-in, before the new PIN is set: page.js asks for a new PIN then).
  @override
  Future<void> clear(String ownerKey) async {
    await store.remove(_pinKey(ownerKey));
    await store.remove(_failsKey(ownerKey));
  }

  /// page.js puts pinFails back to 0 on every successful sign-in. Call after sign-in.
  Future<void> resetFails(String ownerKey) => store.put(_failsKey(ownerKey), '0');

  /// True after a lockout until the person signs in again ([resetFails]/[clear]) and sets a new PIN.
  Future<bool> lockedOut(String ownerKey) async => await _fails(ownerKey) >= maxPinFails;
}
