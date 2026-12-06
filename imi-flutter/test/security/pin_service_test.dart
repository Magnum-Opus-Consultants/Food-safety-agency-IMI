import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/security/kv_store.dart';
import 'package:imi_inspector/security/pin_service.dart';

void main() {
  group('hash identical to pin.js (values from node, crypto.subtle / pbkdf2Sync)', () {
    const salt = '0f1e2d3c4b5a69788796a5b4c3d2e1f0';
    test('150000 iterations, PIN 1234', () {
      expect(pbkdf2Sha256Hex('1234', salt, 150000), '4856baf6a24c4bb8ec8e45614ab5bfe1b31b29fd536d62dd0286fde179992772');
    });
    test('1000 iterations, PIN 482913', () {
      expect(pbkdf2Sha256Hex('482913', salt, 1000), '8de25825f30eff014f53eb11cb0ac52aceadce257d18fac740e3342a13e87ef3');
    });
    test('a record made by the web checks here', () async {
      const web = PinRecord(salt: salt, hash: '4856baf6a24c4bb8ec8e45614ab5bfe1b31b29fd536d62dd0286fde179992772', iter: 150000);
      expect(await checkPinRecord('1234', web), isTrue);
      expect(await checkPinRecord('1235', web), isFalse);
      expect(await checkPinRecord('1234', null), isFalse);
    });
  });

  test('PIN format: 4 to 6 digits only', () {
    for (final ok in ['1234', '12345', '123456', '0000']) {
      expect(pinRe.hasMatch(ok), isTrue, reason: ok);
    }
    for (final bad in ['', '123', '1234567', '12a4', ' 1234', '1234 ', '١٢٣٤', '12.4']) {
      expect(pinRe.hasMatch(bad), isFalse, reason: bad);
    }
  });

  group('PinServiceImpl', () {
    late MemorySecurityStore store;
    late List<String> lockouts;
    late PinServiceImpl pins;
    const a = 'p:person-a';
    const b = 'p:person-b';

    setUp(() {
      store = MemorySecurityStore();
      lockouts = [];
      pins = PinServiceImpl(store: store, iterations: 1000, onLockout: (o) async => lockouts.add(o));
    });

    test('setPin refuses a bad format with pin_format', () async {
      await expectLater(pins.setPin(a, '12'), throwsA(isA<ImiException>().having((e) => e.code, 'code', 'pin_format')));
      expect(await pins.hasPin(a), isFalse);
    });

    test('stores a salted hash, never the PIN', () async {
      await pins.setPin(a, '482913');
      expect(await pins.hasPin(a), isTrue);
      final raw = store.data.values.join('|');
      expect(raw.contains('482913'), isFalse);
      final rec = jsonDecode(store.data['sec.pin.$a']!) as Map<String, dynamic>;
      expect(rec.keys.toSet(), {'salt', 'hash', 'iter'});
      expect(rec['hash'], pbkdf2Sha256Hex('482913', rec['salt'] as String, rec['iter'] as int));
    });

    test('correct and incorrect', () async {
      await pins.setPin(a, '1234');
      expect(await pins.checkPin(a, '9999'), isFalse);
      expect(await pins.failsLeft(a), maxPinFails - 1);
      expect(await pins.checkPin(a, '1234'), isTrue);
      expect(await pins.failsLeft(a), maxPinFails); // a right PIN puts the count back to 0
    });

    test('lockout after MAX fails: PIN deleted, onLockout called once, sign-in needed', () async {
      await pins.setPin(a, '1234');
      for (var i = 1; i < maxPinFails; i++) {
        expect(await pins.checkPin(a, '0000'), isFalse);
        expect(await pins.hasPin(a), isTrue);
        expect(lockouts, isEmpty);
      }
      expect(await pins.checkPin(a, '0000'), isFalse);
      expect(maxPinFails, 5);
      expect(await pins.hasPin(a), isFalse);
      expect(await pins.failsLeft(a), 0);
      expect(await pins.lockedOut(a), isTrue);
      expect(lockouts, [a]);
      // the right PIN no longer opens anything
      expect(await pins.checkPin(a, '1234'), isFalse);
      // after signing in again the person sets a new PIN and is back
      await pins.resetFails(a);
      expect(await pins.lockedOut(a), isFalse);
      await pins.setPin(a, '5678');
      expect(await pins.checkPin(a, '5678'), isTrue);
    });

    test('two owners on one device are kept apart', () async {
      await pins.setPin(a, '1111');
      await pins.setPin(b, '2222');
      expect(await pins.checkPin(a, '2222'), isFalse);
      expect(await pins.checkPin(b, '1111'), isFalse);
      expect(await pins.checkPin(b, '2222'), isTrue);
      for (var i = 1; i < maxPinFails; i++) { // A already has one wrong try above
        await pins.checkPin(a, '0000');
      }
      expect(lockouts, [a]);
      expect(await pins.hasPin(a), isFalse);
      expect(await pins.hasPin(b), isTrue);
      expect(await pins.failsLeft(b), maxPinFails);
      expect(await pins.checkPin(b, '2222'), isTrue);
    });

    test('clear removes PIN and count', () async {
      await pins.setPin(a, '1234');
      await pins.checkPin(a, '0000');
      await pins.clear(a);
      expect(await pins.hasPin(a), isFalse);
      expect(await pins.failsLeft(a), maxPinFails);
      expect(store.data.keys.where((k) => k.endsWith(a)), isEmpty);
    });
  });
}
