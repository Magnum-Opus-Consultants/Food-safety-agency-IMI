// A tiny key/value store for the security module, so the PIN service and the owner salt can be tested without a device.
//
// On the device everything here lives in Android's secure storage (flutter_secure_storage: values encrypted with AES-GCM under a key
// held in the Android Keystore): the PIN hash/salt and fail counter, the owner salt, the phone pass (Bearer token) and the database key.
// Earlier builds kept the PIN records in shared_preferences; [SecureSecurityStore] moves such a value across the first time it is read.
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

abstract class SecurityStore {
  Future<String?> get(String key);
  Future<void> put(String key, String value);
  Future<void> remove(String key);
}

/// The Android secure storage options used everywhere. resetOnError is OFF: on a read error the plugin would otherwise wipe every value,
/// and with it the database key (the encrypted database, and its unsent outbox, could then never be opened again).
const AndroidOptions secureAndroidOptions = AndroidOptions(resetOnError: false);

/// On the device: Android secure storage (Keystore-backed). Created lazily, so constructing it never touches the platform.
class SecureSecurityStore implements SecurityStore {
  final FlutterSecureStorage _secure;

  /// Where earlier builds kept the PIN records (null = no migration).
  final Future<SharedPreferences> Function()? _legacy;

  SecureSecurityStore({FlutterSecureStorage? secure, Future<SharedPreferences> Function()? legacyPrefs, bool migrateLegacy = true})
      : _secure = secure ?? const FlutterSecureStorage(aOptions: secureAndroidOptions),
        _legacy = migrateLegacy ? (legacyPrefs ?? SharedPreferences.getInstance) : null;

  @override
  Future<String?> get(String key) async {
    final v = await _secure.read(key: key);
    if (v != null || _legacy == null) return v;
    // First run of the hardened build: move a value kept in shared_preferences into secure storage, then delete the plain copy.
    final prefs = await _legacy();
    final old = prefs.getString(key);
    if (old == null) return null;
    await _secure.write(key: key, value: old);
    await prefs.remove(key);
    return old;
  }

  @override
  Future<void> put(String key, String value) async {
    await _secure.write(key: key, value: value);
    await _dropLegacy(key);
  }

  @override
  Future<void> remove(String key) async {
    await _secure.delete(key: key);
    await _dropLegacy(key);
  }

  /// Deletes the plain shared_preferences copy of [key], if there is one (no platform call when there is none).
  Future<void> _dropLegacy(String key) async {
    final legacy = _legacy;
    if (legacy == null) return;
    final prefs = await legacy();
    if (prefs.containsKey(key)) await prefs.remove(key);
  }
}

/// Deprecated plain store (shared_preferences), kept only so old data can be read; new code uses [SecureSecurityStore].
class PrefsSecurityStore implements SecurityStore {
  final Future<SharedPreferences> _prefs;
  PrefsSecurityStore([Future<SharedPreferences>? prefs]) : _prefs = prefs ?? SharedPreferences.getInstance();

  @override
  Future<String?> get(String key) async => (await _prefs).getString(key);
  @override
  Future<void> put(String key, String value) async => (await _prefs).setString(key, value);
  @override
  Future<void> remove(String key) async => (await _prefs).remove(key);
}

/// In memory (tests).
class MemorySecurityStore implements SecurityStore {
  final Map<String, String> data = {};
  @override
  Future<String?> get(String key) async => data[key];
  @override
  Future<void> put(String key, String value) async => data[key] = value;
  @override
  Future<void> remove(String key) async => data.remove(key);
}
