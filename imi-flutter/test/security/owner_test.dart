import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/security/kv_store.dart';
import 'package:imi_inspector/security/owner.dart';

void main() {
  // Expected values computed with node from frontend/lib/phone/days.mjs (normaliseLogin, maskLogin, legacyKey with Node's sha256).
  const salt = '00112233445566778899aabbccddeeff';
  const vectors = [
    ['8001 0150-0908 7', '8001015009087', '...9087', 'h:255f2bbeb883ed566476b7654e3e978d'],
    ['JSmith', 'jsmith', 'JSmith', 'h:f6b5f88017c853291acb473c1f8b2628'],
    ['  Thabo.Mokoena ', 'thabo.mokoena', '  Thabo.Mokoena ', 'h:c445343bf17a2efc182792f631cda6a4'],
    ['inspector-1', 'inspector-1', 'inspector-1', 'h:f91607ebb17eca257742c7d983be5e69'],
    ['12345', '12345', '12345', 'h:ff2807e0470ba1f4403e83c867d5ed10'],
  ];

  test('normaliseLogin, maskLogin and the salted fingerprint match the JS', () {
    for (final v in vectors) {
      expect(normaliseLogin(v[0]), v[1], reason: v[0]);
      expect(maskLogin(v[0]), v[2], reason: v[0]);
      expect(legacyKey(salt, v[1]), v[3], reason: v[0]);
      expect(loginFingerprint(salt, v[0]), v[3], reason: v[0]);
    }
    expect(normaliseLogin(null), '');
    expect(maskLogin(null), '');
  });

  test('ownerOf / ownerKeyOf / signedIn', () {
    expect(ownerOf({'person': {'person_id': 'abc', 'owner': 'h:x', 'login_name': 'j'}}), 'p:abc');
    expect(ownerOf({'person': {'owner': 'h:x', 'login_name': 'j'}}), 'h:x');
    expect(ownerOf({'person': {'login_name': 'j'}}), 'j');
    expect(ownerOf({'person': {}}), isNull);
    expect(ownerOf(null), isNull);
    const s = Session(personId: 'abc', loginHint: '...9087', displayName: 'A', roles: [], assignments: []);
    expect(ownerKeyOf(s), 'p:abc');
    expect(ownerKeyOf(null), isNull);
    expect(signedIn({'token': 't', 'person': {'person_id': 'abc'}}), isTrue);
    expect(signedIn({'token': 't', 'person': {}}), isFalse);
    expect(signedIn({'person': {'person_id': 'abc'}}), isFalse);
  });

  test('identityChanged', () {
    expect(identityChanged('p:a', 'p:a'), isFalse);
    expect(identityChanged('p:a', 'p:b'), isTrue);
    expect(identityChanged(null, ''), isFalse);
    expect(identityChanged(null, 'p:a'), isTrue);
    expect(identityChanged('p:a', null), isTrue);
  });

  test('two owners on one device: the second never sees the first one\'s days', () {
    var all = <String, Map<String, Map<String, dynamic>>>{};
    all = withPartition(all, 'p:a', {'r1': {'abattoir_id': 'ab1', 'date': '2026-11-26'}});
    all = withPartition(all, 'p:b', {'r2': {'abattoir_id': 'ab1', 'date': '2026-11-26'}});
    expect(partitionFor(all, 'p:a').keys, ['r1']);
    expect(partitionFor(all, 'p:b').keys, ['r2']);
    expect(partitionFor(all, 'p:c'), isEmpty);
    expect(partitionFor(all, null), isEmpty);
    expect(partitionFor(all, ''), isEmpty);
    // A's days are still there, unchanged, after B worked
    expect(all['p:a']!['r1']!['abattoir_id'], 'ab1');
    // unowned legacy days are kept under a key nobody can have
    final m = migrateLegacy({'r9': 1}, null);
    expect(m.keys, [unclaimed]);
    expect(partitionFor(m, 'p:a'), isEmpty);
  });

  test('visibleDays / mergeVisible', () {
    final part = {
      'r1': {'abattoir_id': 'ab1'},
      'r2': {'abattoir_id': 'ab2'},
    };
    expect(visibleDays(part, ['ab1']).keys, ['r1']);
    expect(visibleDays(part, null), isEmpty);
    final merged = mergeVisible(part, {'r1': {'abattoir_id': 'ab1', 'x': 1}}, ['ab1']);
    expect(merged.keys.toSet(), {'r1', 'r2'});
    expect(merged['r1']!['x'], 1);
  });

  test('claimMap', () {
    final auth = {'token': 't', 'claim': 'h:abc', 'person': {'person_id': 'p1', 'display_name': 'Ann'}};
    expect(claimMap(auth, 'ann'), {
      'h:abc': {'key': 'p:p1', 'label': 'Ann'},
      'ann': {'key': 'p:p1', 'label': 'Ann'},
    });
    expect(claimMap({'person': {}}), isEmpty);
  });

  test('OwnerSalt is made once and kept', () async {
    final store = MemorySecurityStore();
    final s = OwnerSalt(store: store);
    expect(await s.peek(), isNull);
    final one = await s.getOrCreate();
    expect(RegExp(r'^[0-9a-f]{32}$').hasMatch(one), isTrue);
    expect(await OwnerSalt(store: store).getOrCreate(), one);
  });
}
