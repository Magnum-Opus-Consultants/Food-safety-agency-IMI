// The phone's local store (port of frontend/lib/phone/store.js): one key/value table, values kept as JSON text.
// putMany writes several keys in ONE transaction (Codex round 1, finding 6): a local change and its outbox message are saved together
// or not at all. Keys kept: auth, setup, form, forms, daysBy, outbox, staffList, notes (the PIN lives in lib/security).
//
// On the device ([SqfliteKvStore]):
// - the database is encrypted with SQLCipher under a random 256-bit key made once and kept in Android secure storage;
// - the phone pass (the Bearer token inside 'auth') is kept ONLY in secure storage: it is taken out of 'auth' before the row is written
//   and put back when 'auth' is read ([PassInSecureStorage]);
// - an older build's plain database (imi-phone.db) is copied into the encrypted one on first open, then deleted ([migratePlainRows]).
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:path/path.dart' as p;
import 'package:sqflite_sqlcipher/sqflite.dart';

import '../security/kv_store.dart';

abstract class KvStore {
  Future<dynamic> get(String key);
  Future<void> putMany(Map<String, dynamic> entries);
  Future<void> del(String key);
  Future<void> put(String key, dynamic value) => putMany({key: value});

  /// Several keys at once ({key: value}, null when missing): the same values as [get] one by one. Stores that can read them in one go
  /// override it (the encrypted database: one query).
  Future<Map<String, dynamic>> getMany(List<String> keys) async {
    final values = await Future.wait([for (final k in keys) get(k)]);
    return {for (var i = 0; i < keys.length; i++) keys[i]: values[i]};
  }
}

/// Secure-storage key of the phone pass (Bearer token).
const String passSecretKey = 'sec.pass';

/// Secure-storage key of the database key (64 hex = 256 random bits).
const String dbSecretKey = 'sec.dbKey';

/// The plain database of builds before the encryption.
const String legacyPlainDbName = 'imi-phone.db';

/// The encrypted database.
const String encryptedDbName = 'imi-phone-enc.db';

/// 'auth' without its token, and the token (null when there is none).
(Map<String, dynamic>, String?) splitAuth(Map auth) {
  final m = auth.cast<String, dynamic>();
  final t = m['token'];
  return ({...m}..remove('token'), t is String && t.isNotEmpty ? t : null);
}

/// Wraps a [KvStore] so the phone pass never reaches it: the token of 'auth' goes to [secrets], the rest of 'auth' to [inner].
class PassInSecureStorage extends KvStore {
  final KvStore inner;
  final SecurityStore secrets;
  PassInSecureStorage({required this.inner, required this.secrets});

  @override
  Future<dynamic> get(String key) async {
    final v = await inner.get(key);
    if (key != 'auth' || v is! Map) return v;
    final (rest, stray) = splitAuth(v);
    final token = await secrets.get(passSecretKey) ?? stray;
    if (stray != null) {
      // A row written before the pass moved (should not happen after the migration): move it now.
      await secrets.put(passSecretKey, stray);
      await inner.put('auth', rest);
    }
    return token == null ? rest : {...rest, 'token': token};
  }

  /// As [get] for each key, with the database read and the pass read from secure storage running at the same time.
  @override
  Future<Map<String, dynamic>> getMany(List<String> keys) async {
    if (!keys.contains('auth')) return inner.getMany(keys);
    final passRead = secrets.get(passSecretKey);
    final Map<String, dynamic> out;
    final String? kept;
    try {
      out = {...await inner.getMany(keys)};
    } finally {
      kept = await passRead; // always awaited, so a failure of the database read never leaves it unobserved
    }
    final v = out['auth'];
    if (v is! Map) return out;
    final (rest, stray) = splitAuth(v);
    final token = kept ?? stray;
    if (stray != null) {
      // A row written before the pass moved (should not happen after the migration): move it now.
      await secrets.put(passSecretKey, stray);
      await inner.put('auth', rest);
    }
    out['auth'] = token == null ? rest : {...rest, 'token': token};
    return out;
  }

  @override
  Future<void> putMany(Map<String, dynamic> entries) async {
    final a = entries['auth'];
    if (a is! Map) return inner.putMany(entries);
    final (rest, token) = splitAuth(a);
    final before = await secrets.get(passSecretKey);
    if (token != null) {
      await secrets.put(passSecretKey, token);
    } else {
      await secrets.remove(passSecretKey);
    }
    try {
      await inner.putMany({...entries, 'auth': rest});
    } catch (_) {
      // The store said no: put the pass back as it was, so the kept sign-in and its pass still belong together.
      if (before != null) {
        await secrets.put(passSecretKey, before);
      } else {
        await secrets.remove(passSecretKey);
      }
      rethrow;
    }
  }

  @override
  Future<void> del(String key) async {
    await inner.del(key);
    if (key == 'auth') await secrets.remove(passSecretKey);
  }
}

/// Copies an older build's plain rows ({k: JSON text}) into the encrypted store, then deletes the plain database.
/// - rows already in the encrypted store are NOT overwritten ([writeMissing] must skip existing keys), so a re-run after a crash between
///   the copy and the delete never puts older data over newer;
/// - the pass inside 'auth' goes to [secrets] (only when none is kept yet), never into the encrypted rows;
/// - anything failing before the delete leaves the plain database in place, so the next start tries again (the outbox is never lost).
/// Returns the number of rows read from the plain database (0 = nothing to migrate).
Future<int> migratePlainRows({
  required Future<bool> Function() plainExists,
  required Future<Map<String, String>> Function() readPlain,
  required Future<void> Function(Map<String, String> rows) writeMissing,
  required Future<void> Function() deletePlain,
  required SecurityStore secrets,
}) async {
  if (!await plainExists()) return 0;
  final rows = await readPlain();
  final out = <String, String>{...rows};
  final authText = rows['auth'];
  if (authText != null) {
    final a = jsonDecode(authText);
    if (a is Map) {
      final (rest, token) = splitAuth(a);
      if (token != null && await secrets.get(passSecretKey) == null) await secrets.put(passSecretKey, token);
      out['auth'] = jsonEncode(rest);
    }
  }
  if (out.isNotEmpty) await writeMissing(out);
  await deletePlain();
  return rows.length;
}

/// 32 random bytes as 64 hex characters.
String newDbKey([Random? r]) {
  final rnd = r ?? Random.secure();
  return List<int>.generate(32, (_) => rnd.nextInt(256)).map((x) => x.toRadixString(16).padLeft(2, '0')).join();
}

/// The SQLCipher database (table kv(k TEXT PRIMARY KEY, v TEXT)), raw: no pass handling (see [SqfliteKvStore]).
class CipherKvDb extends KvStore {
  final String fileName;
  final String legacyFileName;
  final SecurityStore secrets;
  Future<Database>? _opening;
  CipherKvDb({required this.secrets, this.fileName = encryptedDbName, this.legacyFileName = legacyPlainDbName});

  static Future<void> _create(Database db, int _) => db.execute('CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT NOT NULL)');

  Future<Database> _open() => _opening ??= _doOpen().catchError((Object e) {
        _opening = null; // let a later call try again
        throw e;
      });

  Future<Database> _doOpen() async {
    final dir = await getDatabasesPath();
    final path = p.join(dir, fileName);
    var key = await secrets.get(dbSecretKey);
    if (key == null || key.isEmpty) {
      // No key: a database left without its key can never be read again. Keep it aside (never delete data), start a new one.
      if (await File(path).exists()) await File(path).rename('$path.unreadable-${DateTime.now().millisecondsSinceEpoch}');
      key = newDbKey();
      await secrets.put(dbSecretKey, key);
    }
    final db = await openDatabase(path, password: key, version: 1, onCreate: _create);
    final plainPath = p.join(dir, legacyFileName);
    await migratePlainRows(
      plainExists: () => File(plainPath).exists(),
      readPlain: () async {
        final plain = await openDatabase(plainPath, singleInstance: false); // no password = the plain file
        try {
          final hasKv = await plain.query('sqlite_master', where: "type = 'table' AND name = 'kv'");
          if (hasKv.isEmpty) return <String, String>{};
          return {for (final r in await plain.query('kv')) r['k'] as String: r['v'] as String};
        } finally {
          await plain.close();
        }
      },
      writeMissing: (rows) => db.transaction((t) async {
        for (final e in rows.entries) {
          await t.insert('kv', {'k': e.key, 'v': e.value}, conflictAlgorithm: ConflictAlgorithm.ignore);
        }
      }),
      deletePlain: () => deleteDatabase(plainPath),
      secrets: secrets,
    );
    return db;
  }

  @override
  Future<dynamic> get(String key) async {
    final rows = await (await _open()).query('kv', columns: ['v'], where: 'k = ?', whereArgs: [key]);
    return rows.isEmpty ? null : jsonDecode(rows.first['v'] as String);
  }

  /// One query for all [keys] (the database is opened once and kept: [_open]).
  @override
  Future<Map<String, dynamic>> getMany(List<String> keys) async {
    if (keys.isEmpty) return {};
    final rows = await (await _open())
        .query('kv', columns: ['k', 'v'], where: 'k IN (${List.filled(keys.length, '?').join(', ')})', whereArgs: keys);
    final found = {for (final r in rows) r['k'] as String: r['v'] as String};
    return {for (final k in keys) k: found.containsKey(k) ? jsonDecode(found[k]!) : null};
  }

  @override
  Future<void> putMany(Map<String, dynamic> entries) async {
    final db = await _open();
    final enc = {for (final e in entries.entries) e.key: jsonEncode(e.value)};
    await db.transaction((t) async {
      for (final e in enc.entries) {
        await t.insert('kv', {'k': e.key, 'v': e.value}, conflictAlgorithm: ConflictAlgorithm.replace);
      }
    });
  }

  @override
  Future<void> del(String key) async => (await _open()).delete('kv', where: 'k = ?', whereArgs: [key]);
}

/// On the device: the encrypted database, with the phone pass in Android secure storage.
class SqfliteKvStore extends PassInSecureStorage {
  SqfliteKvStore({String fileName = encryptedDbName, SecurityStore? secrets})
      : this._(secrets ?? SecureSecurityStore(migrateLegacy: false), fileName);
  SqfliteKvStore._(SecurityStore s, String fileName) : super(inner: CipherKvDb(secrets: s, fileName: fileName), secrets: s);
}

/// In memory (tests). [failNext] makes the next putMany fail (a full or closed store), writing nothing.
class MemoryKvStore extends KvStore {
  final Map<String, String> data = {};
  bool failNext = false;

  @override
  Future<dynamic> get(String key) async => data.containsKey(key) ? jsonDecode(data[key]!) : null;

  @override
  Future<void> putMany(Map<String, dynamic> entries) async {
    if (failNext) {
      failNext = false;
      throw StateError('the store refused the save');
    }
    final enc = {for (final e in entries.entries) e.key: jsonEncode(e.value)}; // encode all first: all or nothing
    data.addAll(enc);
  }

  @override
  Future<void> del(String key) async => data.remove(key);
}
