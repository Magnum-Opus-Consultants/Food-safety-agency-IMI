// On-device data protection without a device: the pass kept only in secure storage, the plain-database migration, the database key,
// and the move of the PIN records from shared_preferences into secure storage.
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/security/kv_store.dart';
import 'package:imi_inspector/security/pin_service.dart';
import 'package:imi_inspector/sync/store.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> auth({String? token = 'PASS-123'}) => {
      'token': ?token,
      'device_id': 'dev-1',
      'person': {'display_name': 'Thandi', 'person_id': 'p1', 'login_hint': '...0908'},
      'roles': ['inspector'],
    };

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('PassInSecureStorage', () {
    late MemoryKvStore db;
    late MemorySecurityStore secrets;
    late PassInSecureStorage store;
    setUp(() {
      db = MemoryKvStore();
      secrets = MemorySecurityStore();
      store = PassInSecureStorage(inner: db, secrets: secrets);
    });

    test('the pass goes to secure storage only; the database row has no token', () async {
      await store.putMany({'auth': auth(), 'outbox': {'items': []}});
      expect(secrets.data[passSecretKey], 'PASS-123');
      expect(db.data['auth'], isNot(contains('PASS-123')));
      expect(jsonDecode(db.data['auth']!).containsKey('token'), isFalse);
      expect(db.data['outbox'], isNotNull);
      final back = await store.get('auth') as Map;
      expect(back['token'], 'PASS-123');
      expect(back['person']['person_id'], 'p1');
    });

    test('signing out deletes the pass too', () async {
      await store.put('auth', auth());
      await store.del('auth');
      expect(secrets.data.containsKey(passSecretKey), isFalse);
      expect(await store.get('auth'), isNull);
    });

    test('a failed save puts the earlier pass back', () async {
      await store.put('auth', auth(token: 'OLD'));
      db.failNext = true;
      await expectLater(store.put('auth', auth(token: 'NEW')), throwsStateError);
      expect(secrets.data[passSecretKey], 'OLD');
      expect((await store.get('auth') as Map)['token'], 'OLD');
    });

    test('a stray token in a database row is moved to secure storage', () async {
      await db.put('auth', auth(token: 'STRAY'));
      expect((await store.get('auth') as Map)['token'], 'STRAY');
      expect(secrets.data[passSecretKey], 'STRAY');
      expect(db.data['auth'], isNot(contains('STRAY')));
    });

    test('other keys pass through unchanged', () async {
      await store.put('daysBy', {'p:p1': {}});
      expect(await store.get('daysBy'), {'p:p1': {}});
      expect(secrets.data, isEmpty);
    });
  });

  group('migratePlainRows (plain database of the older build -> encrypted)', () {
    late Map<String, String> plain;
    late Map<String, String> enc;
    late MemorySecurityStore secrets;
    late bool plainThere;

    Future<int> run() => migratePlainRows(
          plainExists: () async => plainThere,
          readPlain: () async => {...plain},
          writeMissing: (rows) async {
            for (final e in rows.entries) {
              enc.putIfAbsent(e.key, () => e.value);
            }
          },
          deletePlain: () async {
            plainThere = false;
            plain.clear();
          },
          secrets: secrets,
        );

    setUp(() {
      secrets = MemorySecurityStore();
      enc = {};
      plainThere = true;
      plain = {
        'auth': jsonEncode(auth()),
        'outbox': jsonEncode({'items': [{'message_id': 'm1'}, {'message_id': 'm2'}]}),
        'daysBy': jsonEncode({'p:p1': {'r1': {'rid': 'r1'}}}),
      };
    });

    test('every row is copied (the outbox is not lost), the pass goes to secure storage, the plain file is deleted', () async {
      expect(await run(), 3);
      expect(jsonDecode(enc['outbox']!)['items'], hasLength(2));
      expect(jsonDecode(enc['daysBy']!)['p:p1'], contains('r1'));
      expect(jsonDecode(enc['auth']!).containsKey('token'), isFalse);
      expect(secrets.data[passSecretKey], 'PASS-123');
      expect(plainThere, isFalse);
    });

    test('nothing to do without a plain database', () async {
      plainThere = false;
      expect(await run(), 0);
      expect(enc, isEmpty);
    });

    test('a re-run after a crash before the delete never puts older rows over newer ones', () async {
      enc['outbox'] = jsonEncode({'items': [{'message_id': 'm1'}, {'message_id': 'm2'}, {'message_id': 'm3'}]});
      await secrets.put(passSecretKey, 'NEWER');
      await run();
      expect(jsonDecode(enc['outbox']!)['items'], hasLength(3));
      expect(secrets.data[passSecretKey], 'NEWER');
      expect(enc['daysBy'], isNotNull);
    });

    test('a failed copy keeps the plain database for the next start', () async {
      final r = migratePlainRows(
        plainExists: () async => true,
        readPlain: () async => plain,
        writeMissing: (_) async => throw StateError('disk full'),
        deletePlain: () async => plainThere = false,
        secrets: secrets,
      );
      await expectLater(r, throwsStateError);
      expect(plainThere, isTrue);
    });
  });

  test('the database key is 256 random bits (64 hex)', () {
    final a = newDbKey(), b = newDbKey();
    expect(a, matches(RegExp(r'^[0-9a-f]{64}$')));
    expect(a, isNot(b));
  });

  group('SecureSecurityStore', () {
    test('a PIN record kept by the older build in shared_preferences moves to secure storage on first read', () async {
      SharedPreferences.setMockInitialValues({'sec.pin.p:p1': '{"salt":"00","hash":"11","iter":1000}', 'sec.pinFails.p:p1': '2'});
      FlutterSecureStorage.setMockInitialValues({});
      final s = SecureSecurityStore();
      expect(await s.get('sec.pinFails.p:p1'), '2');
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString('sec.pinFails.p:p1'), isNull);
      expect(await const FlutterSecureStorage().read(key: 'sec.pinFails.p:p1', aOptions: secureAndroidOptions), '2');
      expect(await PinServiceImpl(store: s).hasPin('p:p1'), isTrue);
      expect(prefs.getString('sec.pin.p:p1'), isNull);
    });

    test('put and remove clear any plain copy', () async {
      SharedPreferences.setMockInitialValues({'sec.ownerSalt': 'abc'});
      FlutterSecureStorage.setMockInitialValues({});
      final s = SecureSecurityStore();
      await s.put('sec.ownerSalt', 'def');
      expect((await SharedPreferences.getInstance()).getString('sec.ownerSalt'), isNull);
      expect(await s.get('sec.ownerSalt'), 'def');
      await s.remove('sec.ownerSalt');
      expect(await s.get('sec.ownerSalt'), isNull);
    });
  });
}
