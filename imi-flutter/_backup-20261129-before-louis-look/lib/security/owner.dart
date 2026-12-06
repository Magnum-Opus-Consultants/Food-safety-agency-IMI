// Port of the owner/identity helpers of frontend/lib/phone/days.mjs. The device keeps every cached day, answer and unsent message
// PER PERSON: a second person signing in on the same tablet must never be shown the first person's days. The earlier person's work
// stays on the device, apart, until that person signs in again. Pure logic plus the device's owner salt.
//
// The owner key of a sign-in is 'p:<person_id>'. The salted fingerprint 'h:<32 hex>' of a login name is the same stop-gap as the web
// (days.mjs "HONESTLY"): it hides the login name (it may be an ID number) from casual viewing, NOT from someone holding the device.
import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';

import '../core/services.dart';
import 'kv_store.dart';

const String unclaimed = '(unclaimed)';
const String personPrefix = 'p:';
const String hashedPrefix = 'h:';

/// The owner key of a signed-in [Session]: `p:<person_id>` (null with no session / no id).
String? ownerKeyOf(Session? s) => (s == null || s.personId.isEmpty) ? null : '$personPrefix${s.personId}';

/// days.mjs ownerOf, for a kept sign-in map shaped as the web keeps it ({person: {person_id, owner, login_name}}).
String? ownerOf(Map<String, dynamic>? auth) {
  final p = auth?['person'];
  if (p is! Map) return null;
  final id = p['person_id'];
  if (id is String && id.isNotEmpty) return '$personPrefix$id';
  final owner = p['owner'];
  if (owner is String && owner.isNotEmpty) return owner;
  final login = p['login_name'];
  return (login is String && login.isNotEmpty) ? login : null;
}

/// days.mjs signedIn: a pass AND an owner key.
bool signedIn(Map<String, dynamic>? auth) {
  final t = auth?['token'];
  return t != null && t != '' && t != false && ownerOf(auth) != null;
}

/// days.mjs ownerLabel: what another person on this device may be shown: the display name, else the hint.
String? ownerLabel(Map<String, dynamic>? auth) {
  final p = auth?['person'];
  if (p is! Map) return null;
  for (final k in const ['display_name', 'login_hint']) {
    final v = p[k];
    if (v is String && v.isNotEmpty) return v;
  }
  return null;
}

/// The same rule as the server's people.ids.mask_login: a name with 6 or more digits anywhere shows only its last 4 digits.
String maskLogin(String? login) {
  final s = login ?? '';
  final digits = s.replaceAll(RegExp(r'\D'), '');
  return digits.length >= 6 ? '...${digits.substring(digits.length - 4)}' : s;
}

/// The same rule as the server's people.ids.normalise_login: trimmed, lower case; an all-digit name typed with spaces or dashes
/// loses them ("8001 0150-0908 7" is the ID number).
String normaliseLogin(String? typed) {
  final s = (typed ?? '').trim().toLowerCase();
  final compact = s.replaceAll(RegExp(r'[\s-]'), '');
  return RegExp(r'^\d+$').hasMatch(compact) ? compact : s;
}

/// days.mjs legacyKey: 'h:' + first 32 hex of SHA-256(`<salt>\n<login lower-cased>`).
String legacyKey(String salt, String? login) {
  final d = sha256.convert(utf8.encode('$salt\n${(login ?? '').toLowerCase()}')).toString();
  return '$hashedPrefix${d.substring(0, 32)}';
}

/// The fingerprint a typed login is claimed under (page.js SignIn: legacyKey(salt, normaliseLogin(typed))).
String loginFingerprint(String salt, String typedLogin) => legacyKey(salt, normaliseLogin(typedLogin));

/// days.mjs claimMap: { old key: {key, label} } a sign-in claims. Nothing is claimed with no owner.
Map<String, Map<String, String?>> claimMap(Map<String, dynamic>? auth, [String? typed]) {
  final me = ownerOf(auth);
  if (me == null) return {};
  final t = {'key': me, 'label': ownerLabel(auth)};
  final map = <String, Map<String, String?>>{};
  final claim = auth?['claim'];
  if (claim is String && claim.isNotEmpty) map[claim] = t;
  if (typed != null && typed.isNotEmpty) map[typed] = t;
  return map;
}

/// days.mjs partitionFor: all = { owner key: { record id: day } } -> that owner's days only ({} for no owner).
Map<String, T> partitionFor<T>(Map<String, Map<String, T>>? all, String? owner) =>
    (owner == null || owner.isEmpty || all == null) ? <String, T>{} : (all[owner] ?? <String, T>{});

/// days.mjs withPartition: a NEW map with that owner's partition replaced.
Map<String, Map<String, T>> withPartition<T>(Map<String, Map<String, T>>? all, String owner, Map<String, T> days) =>
    {...?all, owner: days};

bool _inScope(Map<String, dynamic> day, List<String>? abattoirIds) => abattoirIds != null && abattoirIds.contains(day['abattoir_id']);

/// days.mjs visibleDays: only the days of abattoirs this sign-in may work at.
Map<String, Map<String, dynamic>> visibleDays(Map<String, Map<String, dynamic>>? days, List<String>? abattoirIds) => {
      for (final e in (days ?? const <String, Map<String, dynamic>>{}).entries)
        if (_inScope(e.value, abattoirIds)) e.key: e.value,
    };

/// days.mjs mergeVisible: edited visible days put back, the owner's out-of-scope days left as they were.
Map<String, Map<String, dynamic>> mergeVisible(
        Map<String, Map<String, dynamic>>? partition, Map<String, Map<String, dynamic>> visibleNew, List<String>? abattoirIds) =>
    {
      for (final e in (partition ?? const <String, Map<String, dynamic>>{}).entries)
        if (!_inScope(e.value, abattoirIds)) e.key: e.value,
      ...visibleNew,
    };

/// days.mjs migrateLegacy: days with no owner go to the owner then, else under a key nobody can have (kept, never shown).
Map<String, Map<String, T>> migrateLegacy<T>(Map<String, T>? legacyDays, String? owner) =>
    {(owner == null || owner.isEmpty) ? unclaimed : owner: legacyDays ?? <String, T>{}};

/// days.mjs identityChanged: a different person (or signed in/out) than the one whose days are loaded.
bool identityChanged(String? prevOwner, String? nextOwner) =>
    ((prevOwner?.isEmpty ?? true) ? null : prevOwner) != ((nextOwner?.isEmpty ?? true) ? null : nextOwner);

/// The device's own random owner salt (page.js 'ownerSalt': 16 random bytes, hex), made once and kept.
class OwnerSalt {
  static const String storeKey = 'sec.ownerSalt';
  final SecurityStore store;
  OwnerSalt({SecurityStore? store}) : store = store ?? SecureSecurityStore();

  Future<String?> peek() => store.get(storeKey);

  Future<String> getOrCreate() async {
    final have = await store.get(storeKey);
    if (have != null && have.isNotEmpty) return have;
    final r = Random.secure();
    final salt = List<int>.generate(16, (_) => r.nextInt(256)).map((x) => x.toRadixString(16).padLeft(2, '0')).join();
    await store.put(storeKey, salt);
    return salt;
  }
}
