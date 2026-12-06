// The app update ("Update available"): the app finds a newer version itself, downloads it, checks it, and opens Android's installer;
// the person confirms Android's one "Update" prompt. Android never lets a side-loaded app install itself silently.
//
// WHEN IT CHECKS: after sign-in or unlock (the home screen calls checkSoon), then while the app is open on the existing sync timer
// (listenTo(imi.syncStatus): a sync event with signal checks again once the last good check is [checkEvery] old, or [retryEvery] after
// one that failed). GET /download/app-latest.json goes over the app's pinned HTTPS client with its normal headers (ApiClient.appLatest).
// Anything but 200 with a complete JSON is "no update info": nothing changes on screen and it is tried again later. Never an error
// dialog: a newer version is a card on the home screen and in the sidebar.
//
// THE POPUP (as the FSA Inspector (Veritas) app's "Updating the app", 29 Nov 2026): when the check made after a sign-in or an unlock
// finds a newer version, the home screen also offers it in a popup, Later or Update now, the download's progress in the popup
// (lib/ui/widgets/update_prompt.dart; [shouldOffer]). "Later" is remembered for that version ([decline]): an unlock does not ask
// again for it, a newer version is asked for, and a fresh sign-in always asks again (signing in again is how an update is picked
// up, so one stray "Later" never leaves a phone on an old version). Only at sign-in or unlock, never during work.
//
// THE UPDATE (start): Android 8+ asks once that this app may install updates (needsPermission: the Allow screen explains it); then the
// APK is downloaded over the same pinned client into the app's own cache (<cache>/updates/; no other app can write there), with
// progress and Cancel. Its size and SHA-256 must equal app-latest.json: a file that does not is deleted and never shown to Android.
// After a good download the older downloaded APKs are deleted, and Android's installer is opened through the FileProvider.
//
// SAFETY:
// - Android's installer opens only when the home screen is in front with nothing over it (no dialog, no sheet, no day, Morning or
//   signature screen) and the app is in the foreground ([safeToInstall], set by the home screen). A download that finishes at any
//   other moment waits, and the card then offers "Install the update".
// - KEEPING THE DATA: an update is the same package (za.co.fsapty.imi_inspector) signed with the same release key (build_release.ps1),
//   so Android replaces the app's code and keeps ALL of its data: the database with the outbox and the days, the preferences, and
//   the secure storage with the pass and the PIN (its Android Keystore keys belong to the app's user id, which an update keeps).
//   Nothing here signs out, clears or deletes anything except this module's own files in <cache>/updates/
//   (test/update/app_updater_test.dart checks that the rest of the cache and the store are left alone).
// - FLAG_SECURE, the auto-lock and the certificate pinning are not touched: the download is one more call of the pinned client.
import 'dart:async';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../core/api_client.dart';
import '../core/config.dart';
import '../core/services.dart';
import '../security/cert_pins.dart' show isCertificateFailure, untrustedServerText;
import 'update_info.dart';
import 'update_platform.dart';

/// The folder under the app's cache that holds downloads (android/app/src/main/res/xml/update_paths.xml shares only this one).
const String updatesFolder = 'updates';

String apkName(int versionCode) => 'imi-inspector-$versionCode.apk';
final RegExp _apkFile = RegExp(r'^imi-inspector-(\d+)\.apk$');

// ---- what the card says (plain words, as the rest of the app) ----
const String updateMismatchText = 'The download is not the published update (its size or fingerprint is wrong), so it was deleted and '
    'nothing was installed. Try again later; if it happens again, phone the regional manager.';
const String updateNoSignalText = 'No signal: the update could not be downloaded. Try again when there is signal.';
const String updateStalledText = 'The download stopped: the signal was lost. Try again when there is signal.';
const String updateSignInText = 'Sign in again (with signal), then tap Update.';
const String updateInstallerOpenedText = 'Android asks you to confirm: tap Update there. Your work on this device is kept.';
const String updateInstallerFailedText = "Android's installer could not be opened. Try again.";
String updateRefusedText(int status) => 'The update could not be downloaded (refused, $status). Try again later.';
String updateNoRoomText(UpdateInfo i) => 'This device could not save the update (${i.sizeText}). Free some space, then try again.';

enum UpdatePhase {
  none, // no newer version known
  available, // a newer version: "Update"
  downloading, // progress and Cancel
  verifying, // size and SHA-256 being checked
  ready, // downloaded and checked: Android's installer is (or can be) opened
  failed, // the last try failed: [AppUpdater.message] says why; "Try again"
}

/// What a tap on Update led to.
enum UpdateStep { nothing, busy, needsPermission, installerOpened, waiting, failed, cancelled }

class _Mismatch implements Exception {
  const _Mismatch();
}

class _Cancelled implements Exception {
  const _Cancelled();
}

class _Refused implements Exception {
  final int status;
  const _Refused(this.status);
}

/// One download: its cancel switch.
class _Run {
  bool cancelled = false;
  final Completer<void> abort = Completer<void>();
  void Function()? onCancel;
  void cancel() {
    cancelled = true;
    if (!abort.isCompleted) abort.complete();
    onCancel?.call();
  }
}

class _DigestSink implements Sink<Digest> {
  Digest? value;
  @override
  void add(Digest d) => value = d;
  @override
  void close() {}
}

class AppUpdater extends ChangeNotifier {
  final ApiClient api;

  /// The phone pass (null when nobody is signed in: then nothing is checked or downloaded).
  final String? Function() pass;
  final UpdatePlatform platform;
  final Future<Directory> Function() cacheDir;

  /// Where "Later" is remembered (the app's own support folder: not the cache, which Android may empty).
  final Future<Directory> Function() supportDir;
  final DateTime Function() now;

  /// This build's version code (used when the platform cannot say which one is installed).
  final int builtVersionCode;
  final Duration checkEvery;
  final Duration retryEvery;

  /// Two triggers at once (an unlock and a sync event) make one check.
  final Duration minGap;

  /// No byte for this long = the download stopped.
  final Duration stallTimeout;

  AppUpdater({
    required this.api,
    required this.pass,
    required this.platform,
    Future<Directory> Function()? cacheDir,
    Future<Directory> Function()? supportDir,
    DateTime Function()? now,
    this.builtVersionCode = ImiConfig.appBuild,
    this.checkEvery = const Duration(hours: 4),
    this.retryEvery = const Duration(minutes: 15),
    this.minGap = const Duration(minutes: 1),
    this.stallTimeout = const Duration(seconds: 60),
  })  : cacheDir = cacheDir ?? getApplicationCacheDirectory,
        supportDir = supportDir ?? getApplicationSupportDirectory,
        now = now ?? DateTime.now;

  /// Set by the home screen while it is shown: true when nothing covers it and the app is in the foreground (see SAFETY above).
  bool Function()? safeToInstall;

  UpdateInfo? _info;
  UpdatePhase _phase = UpdatePhase.none;
  int _received = 0;
  int _shownPct = -1;
  String? _message;
  File? _ready;
  int? _installed;
  DateTime? _lastCheck;
  DateTime? _nextCheck;
  bool _checking = false;
  bool _starting = false;
  _Run? _run;
  Future<void>? _writing; // the piece being written (waited for before the file is closed)
  Future<void>? _cleaning;
  StreamSubscription<SyncStatus>? _sub;
  bool _disposed = false;

  /// The newer version (null when there is none).
  UpdateInfo? get info => _phase == UpdatePhase.none ? null : _info;
  UpdatePhase get phase => _phase;
  int get received => _received;
  int get total => _info?.size ?? 0;
  double get progress => total > 0 ? (_received / total).clamp(0.0, 1.0) : 0.0;

  /// Why the last try failed, or what to do now (Android's prompt is open).
  String? get message => _message;
  bool get busy => _phase == UpdatePhase.downloading || _phase == UpdatePhase.verifying || _run != null || _starting;

  void _changed() {
    if (!_disposed) notifyListeners();
  }

  /// The installed app's version code: the platform's answer (the truth), else this build's.
  Future<int> installedVersionCode() async {
    final known = _installed;
    if (known != null) return known;
    int? v;
    try {
      v = await platform.installedVersionCode();
    } catch (_) {}
    return _installed = v ?? builtVersionCode;
  }

  // ---------------- checking ----------------

  /// Checks on the existing sync timer: each sync event with signal is a chance; a check is made when one is due.
  void listenTo(Stream<SyncStatus> events) {
    _sub?.cancel();
    _sub = events.listen((s) {
      if (s.online) unawaited(maybeCheck());
    });
  }

  /// Checks when the next check is due ([checkEvery] after a good one, [retryEvery] after one that failed).
  Future<void> maybeCheck() async {
    final next = _nextCheck;
    if (next != null && now().isBefore(next)) return;
    await check();
  }

  /// After sign-in or unlock: checks now (unless one was made less than [minGap] ago). Completes when the check in hand (this one, or
  /// one already running) is done, so the home screen can then offer the popup.
  Future<void> checkSoon() async {
    final last = _lastCheck;
    if (last != null && now().difference(last) < minGap) return _inFlight ?? Future<void>.value();
    await check();
  }

  /// The check running now (or the last one).
  Future<void>? _inFlight;

  /// One check of app-latest.json. Never throws; a failure changes nothing on screen. A call while one runs waits for that one.
  Future<void> check() {
    if (_checking) return _inFlight ?? Future<void>.value();
    if (busy || _disposed) return Future<void>.value();
    final token = pass();
    if (token == null || token.isEmpty) return Future<void>.value();
    _checking = true;
    _lastCheck = now();
    return _inFlight = _checkWith(token);
  }

  Future<void> _checkWith(String token) async {
    try {
      final installed = await installedVersionCode();
      final r = await api.appLatest(token);
      final got = r.status == 200 ? UpdateInfo.parse(r.body) : null;
      if (got == null && r.status != 404) {
        _nextCheck = now().add(retryEvery); // no update info: try again later
        return;
      }
      _nextCheck = now().add(checkEvery);
      if (busy || _disposed) return; // a download started meanwhile: it is not disturbed
      if (got != null && got.isNewerThan(installed)) {
        final had = _info;
        if (had == null || !had.sameFileAs(got) || _phase == UpdatePhase.none) {
          _info = got;
          _ready = null;
          _message = null;
          _phase = UpdatePhase.available;
          _changed();
        } else if (had.notes != got.notes || had.versionName != got.versionName) {
          _info = got;
          _changed();
        }
      } else if (_phase != UpdatePhase.none || _info != null) {
        // 404 (nothing published) or not newer (e.g. just installed): no card.
        _info = null;
        _ready = null;
        _message = null;
        _phase = UpdatePhase.none;
        _changed();
      }
    } catch (_) {
      _nextCheck = now().add(retryEvery);
    } finally {
      _checking = false;
    }
  }

  // ---------------- the popup ----------------

  static const String declinedFile = 'update_declined';
  int? _declined;
  bool _declinedRead = false;

  /// The version code the person last answered "Later" to in the popup (null: none).
  Future<int?> declinedVersion() async {
    if (_declinedRead) return _declined;
    try {
      final f = File(p.join((await supportDir()).path, declinedFile));
      if (await f.exists()) _declined = int.tryParse((await f.readAsString()).trim());
    } catch (_) {/* not remembered: the popup asks again */}
    _declinedRead = true;
    return _declined;
  }

  /// "Later" in the popup: this version (else [versionCode]) is not offered in the popup again after an unlock. The card stays.
  void decline([int? versionCode]) {
    final code = versionCode ?? _info?.versionCode;
    if (code == null) return;
    _declined = code;
    _declinedRead = true;
    unawaited(() async {
      try {
        await File(p.join((await supportDir()).path, declinedFile)).writeAsString('$code', flush: true);
      } catch (_) {/* not remembering is a nuisance, not a failure */}
    }());
  }

  /// Whether the popup offers the update now: a newer version not yet installed; after a fresh sign-in always, after an unlock not
  /// when "Later" was answered to this version.
  Future<bool> shouldOffer({required bool freshSignIn}) async {
    final i = info;
    if (i == null || busy) return false;
    if (_phase != UpdatePhase.available && _phase != UpdatePhase.failed && _phase != UpdatePhase.ready) return false;
    if (freshSignIn) return true;
    final d = await declinedVersion();
    return d == null || d < i.versionCode;
  }

  // ---------------- updating ----------------

  /// A tap on Update (or Install, or Try again): may-install check, download (or the download already made), check, Android's installer.
  Future<UpdateStep> start() async {
    final info = _info;
    if (info == null || _phase == UpdatePhase.none) return UpdateStep.nothing;
    if (busy) return UpdateStep.busy;
    _starting = true;
    try {
      bool may;
      try {
        may = await platform.canInstall();
      } catch (_) {
        may = false;
      }
      if (!may) return UpdateStep.needsPermission;
      var apk = _ready;
      if (apk == null || !await _stillThere(apk, info)) {
        _ready = null;
        await _cleaning;
        apk = await _existing(info) ?? await _download(info);
        if (apk == null) return _phase == UpdatePhase.failed ? UpdateStep.failed : UpdateStep.cancelled;
      }
      return await _offerInstall(apk);
    } finally {
      _starting = false;
    }
  }

  /// Stops a download; what was downloaded is deleted and the card offers Update again.
  void cancel() => _run?.cancel();

  Future<bool> canInstall() async {
    try {
      return await platform.canInstall();
    } catch (_) {
      return false;
    }
  }

  Future<bool> openInstallSettings() async {
    try {
      return await platform.openInstallSettings();
    } catch (_) {
      return false;
    }
  }

  Future<UpdateStep> _offerInstall(File apk) async {
    if (!(safeToInstall?.call() ?? false)) {
      _message = null;
      _changed();
      return UpdateStep.waiting; // the card offers "Install the update" when the home screen is in front again
    }
    bool ok;
    try {
      ok = await platform.install(apk.path);
    } catch (_) {
      ok = false;
    }
    _message = ok ? updateInstallerOpenedText : updateInstallerFailedText;
    _changed();
    return ok ? UpdateStep.installerOpened : UpdateStep.failed;
  }

  Future<Directory> _dir() async {
    final d = Directory(p.join((await cacheDir()).path, updatesFolder));
    await d.create(recursive: true);
    return d;
  }

  Future<bool> _stillThere(File apk, UpdateInfo info) async {
    try {
      return await apk.exists() && await apk.length() == info.size && p.basename(apk.path) == apkName(info.versionCode);
    } catch (_) {
      return false;
    }
  }

  /// A download of this same update already on the device (e.g. the app was closed at Android's prompt): used when it still checks.
  Future<File?> _existing(UpdateInfo info) async {
    try {
      final f = File(p.join((await _dir()).path, apkName(info.versionCode)));
      if (!await f.exists()) return null;
      if (await f.length() != info.size) {
        await f.delete();
        return null;
      }
      _phase = UpdatePhase.verifying;
      _changed();
      final hex = (await sha256.bind(f.openRead()).first).toString();
      if (hex != info.sha256) {
        await f.delete();
        _phase = UpdatePhase.available;
        return null;
      }
      _ready = f;
      _phase = UpdatePhase.ready;
      _message = null;
      _changed();
      return f;
    } catch (_) {
      _phase = UpdatePhase.available;
      return null;
    }
  }

  Future<File?> _download(UpdateInfo info) async {
    final token = pass();
    if (token == null || token.isEmpty) return _fail(updateSignInText);
    final run = _Run();
    _run = run;
    _writing = null;
    _received = 0;
    _shownPct = -1;
    _message = null;
    _phase = UpdatePhase.downloading;
    _changed();
    File? part;
    RandomAccessFile? out;
    try {
      final dir = await _dir();
      part = File(p.join(dir.path, '${apkName(info.versionCode)}.part'));
      final res = await api.appUpdateApk(token, abortTrigger: run.abort.future);
      if (run.cancelled || res.statusCode != 200 || (res.contentLength != null && res.contentLength != info.size)) {
        unawaited(res.stream.listen(null, onError: (_) {}).cancel()); // closes the connection
        if (run.cancelled) throw const _Cancelled();
        if (res.statusCode != 200) throw _Refused(res.statusCode);
        throw const _Mismatch(); // the server announces another size: refused before downloading it
      }
      out = await part.open(mode: FileMode.write);
      final digest = _DigestSink();
      final hasher = sha256.startChunkedConversion(digest);
      await _pump(res.stream, out, hasher, info, run);
      await out.close();
      out = null;
      hasher.close();
      _phase = UpdatePhase.verifying;
      _changed();
      if (_received != info.size || digest.value?.toString() != info.sha256) throw const _Mismatch();
      final apk = await part.rename(p.join(dir.path, apkName(info.versionCode)));
      await _deleteAllBut(dir, apk.path); // older downloaded APKs
      _ready = apk;
      _phase = UpdatePhase.ready;
      _message = null;
      _changed();
      return apk;
    } catch (e) {
      try {
        await _writing;
      } catch (_) {}
      try {
        await out?.close();
      } catch (_) {}
      try {
        if (part != null && await part.exists()) await part.delete();
      } catch (_) {}
      if (e is _Cancelled || run.cancelled) {
        _received = 0;
        _phase = UpdatePhase.available;
        _message = null;
        _changed();
        return null;
      }
      return _fail(_failureText(e, info));
    } finally {
      if (identical(_run, run)) _run = null;
    }
  }

  /// Copies the body into [out] and the hash, one piece at a time (the stream waits while a piece is written).
  Future<void> _pump(Stream<List<int>> body, RandomAccessFile out, Sink<List<int>> hasher, UpdateInfo info, _Run run) {
    final done = Completer<void>();
    late final StreamSubscription<List<int>> sub;
    void stop(Object e) {
      if (!done.isCompleted) done.completeError(e);
      unawaited(sub.cancel());
    }

    sub = body.timeout(stallTimeout).listen(
      (chunk) {
        sub.pause();
        final w = _writing = () async {
          if (run.cancelled) throw const _Cancelled();
          _received += chunk.length;
          if (_received > info.size) throw const _Mismatch(); // more than announced: stopped at once
          hasher.add(chunk);
          await out.writeFrom(chunk);
          final pct = _received * 100 ~/ info.size;
          if (pct != _shownPct) {
            _shownPct = pct;
            _changed();
          }
        }();
        w.then((_) {
          if (!done.isCompleted) sub.resume();
        }, onError: stop);
      },
      onError: stop,
      onDone: () {
        if (!done.isCompleted) done.complete();
      },
      cancelOnError: true,
    );
    run.onCancel = () => stop(const _Cancelled());
    if (run.cancelled) stop(const _Cancelled()); // cancelled while the answer was on its way
    return done.future;
  }

  String _failureText(Object e, UpdateInfo info) {
    if (e is _Mismatch) return updateMismatchText;
    if (e is _Refused) return updateRefusedText(e.status);
    if (e is TimeoutException) return updateStalledText;
    if (isCertificateFailure(e)) return untrustedServerText;
    if (e is FileSystemException) return updateNoRoomText(info);
    return updateNoSignalText;
  }

  File? _fail(String text) {
    _phase = UpdatePhase.failed;
    _message = text;
    _changed();
    return null;
  }

  Future<void> _deleteAllBut(Directory dir, String keep) async {
    await for (final f in dir.list()) {
      if (f is File && f.path != keep) {
        try {
          await f.delete();
        } catch (_) {}
      }
    }
  }

  /// At start-up: deletes what an earlier run left in `<cache>/updates/` (APKs of the installed version or older, unfinished downloads).
  /// Touches nothing else.
  Future<void> cleanUp() => _cleaning ??= _cleanUpNow();

  Future<void> _cleanUpNow() async {
    try {
      final installed = await installedVersionCode();
      final dir = Directory(p.join((await cacheDir()).path, updatesFolder));
      if (!await dir.exists()) return;
      await for (final f in dir.list()) {
        if (f is! File) continue;
        final m = _apkFile.firstMatch(p.basename(f.path));
        final code = m == null ? null : int.tryParse(m.group(1)!);
        if (code == null || code <= installed) {
          try {
            await f.delete();
          } catch (_) {}
        }
      }
    } catch (_) {/* next start */}
  }

  @override
  void dispose() {
    _disposed = true;
    _sub?.cancel();
    _run?.cancel();
    super.dispose();
  }
}
