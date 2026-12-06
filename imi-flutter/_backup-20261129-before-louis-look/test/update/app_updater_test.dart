// The app update without a network or a device: when it checks, what it sends, the download with its size and SHA-256 check, Cancel,
// "Allow from this source", installing only when it is safe, the clean-up, and that nothing else on the device is touched.
// INVENTED DATA ONLY.
import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/security/cert_pins.dart' show untrustedServerText;
import 'package:imi_inspector/sync/store.dart';
import 'package:imi_inspector/update/app_updater.dart';
import 'package:path/path.dart' as p;

import '../sync/sync_test.dart' show FakeServer, make;
import 'update_fakes.dart';

/// Waits (real time, at most 5 s) until [ok] is true: file writes finish on the real event loop.
Future<void> waitFor(bool Function() ok) async {
  final until = DateTime.now().add(const Duration(seconds: 5));
  while (!ok() && DateTime.now().isBefore(until)) {
    await Future<void>.delayed(const Duration(milliseconds: 10));
  }
}

void main() {
  late Directory cache;
  late FakeUpdateServer server;
  late FakeUpdatePlatform platform;
  final apk = fakeApk(300 * 1024 + 17); // five pieces of 64 KB and a bit

  setUp(() {
    cache = Directory.systemTemp.createTempSync('imi_update_test_');
    server = FakeUpdateServer()
      ..latest = latestFor(apk)
      ..apk = apk;
    platform = FakeUpdatePlatform();
  });
  tearDown(() {
    try {
      cache.deleteSync(recursive: true);
    } catch (_) {}
  });

  Directory updates() => Directory(p.join(cache.path, updatesFolder));
  List<String> updateFiles() =>
      updates().existsSync() ? (updates().listSync().map((f) => p.basename(f.path)).toList()..sort()) : const <String>[];

  group('check', () {
    test('a newer version: the card data, asked with the pass and the phone mark, redirects not followed', () async {
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(u.phase, UpdatePhase.available);
      expect(u.info!.versionName, '0.2.1');
      expect(u.info!.versionCode, 3);
      expect(u.info!.notes, 'Test update');
      final r = server.requests.single;
      expect(r.method, 'GET');
      expect(r.url.toString(), '$testBase/download/app-latest.json');
      expect(r.headers['Authorization'], 'Bearer pass-1');
      expect(r.headers['X-IMI-Phone-Page'], '2');
      expect(r.followRedirects, isFalse);
    });

    test('the same or an older version code: no card', () async {
      for (final code in [2, 1]) {
        server.latest = latestFor(apk, code: code, name: '0.2.$code');
        final u = makeUpdater(server, platform, cache);
        await u.check();
        expect(u.info, isNull, reason: 'code $code');
        expect(u.phase, UpdatePhase.none);
      }
    });

    test('the installed version code comes from Android when it can say (else the build constant)', () async {
      platform.versionCode = 3; // e.g. a 0.2.1 build whose Dart constant was left at 2: no update loop
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(u.info, isNull);
      platform.versionCode = null;
      final u2 = makeUpdater(server, platform, cache);
      await u2.check();
      expect(u2.info, isNotNull, reason: 'falls back to builtVersionCode 2');
    });

    test('anything but 200 with valid JSON is "no update info": quiet, no throw, no card', () async {
      final cases = <String, void Function()>{
        '401': () => server.latestStatus = 401,
        '302 (pass refused)': () => server
          ..latestStatus = 302
          ..latestHeaders = {'location': '$testBase/login'},
        '500': () => server.latestStatus = 500,
        'HTML': () => server.latest = '<html>Sign in</html>',
        'bad JSON': () => server.latest = '{"version_code": 3,',
        'missing sha256': () => server.latest = (latestFor(apk)..remove('sha256')),
        'version code as text': () => server.latest = {...latestFor(apk), 'version_code': '3'},
        'no signal': () => server.offline = true,
      };
      for (final e in cases.entries) {
        server = FakeUpdateServer()
          ..latest = latestFor(apk)
          ..apk = apk;
        e.value();
        final u = makeUpdater(server, platform, cache);
        await u.check(); // never throws
        expect(u.info, isNull, reason: e.key);
        expect(u.phase, UpdatePhase.none, reason: e.key);
      }
    });

    test('a byte order mark before the JSON is accepted (a file saved by hand)', () async {
      server.latest = '﻿{"version_name":"0.2.1","version_code":3,"size":${apk.length},"sha256":"${sha256Hex(apk)}","notes":"Test update"}';
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(u.info?.versionCode, 3);
    });

    test('nobody signed in: nothing is asked', () async {
      final u = makeUpdater(server, platform, cache, pass: null);
      await u.check();
      await u.checkSoon();
      expect(server.requests, isEmpty);
    });

    test('timing: every 4 hours after a good check, 15 minutes after a failed one; sign-in/unlock checks unless one ran a minute ago',
        () async {
      var t = DateTime.utc(2026, 11, 28, 6);
      final u = makeUpdater(server, platform, cache, now: () => t);
      await u.checkSoon();
      expect(server.latestCalls, 1);
      await u.checkSoon(); // the same minute (unlock + sync event at once)
      expect(server.latestCalls, 1);
      t = t.add(const Duration(hours: 1));
      await u.maybeCheck();
      expect(server.latestCalls, 1, reason: 'not due yet');
      await u.checkSoon(); // an unlock an hour later checks
      expect(server.latestCalls, 2);
      t = t.add(const Duration(hours: 4, minutes: 1));
      await u.maybeCheck();
      expect(server.latestCalls, 3);

      server.offline = true; // a failed check: tried again after 15 minutes, the card stays as it was
      t = t.add(const Duration(hours: 4, minutes: 1));
      await u.maybeCheck();
      expect(server.latestCalls, 4);
      expect(u.info, isNotNull, reason: 'a failed check changes nothing on screen');
      t = t.add(const Duration(minutes: 10));
      await u.maybeCheck();
      expect(server.latestCalls, 4);
      server.offline = false;
      t = t.add(const Duration(minutes: 6));
      await u.maybeCheck();
      expect(server.latestCalls, 5);
    });

    test('checks ride on the sync events (the existing timer), only with signal', () async {
      final events = StreamController<SyncStatus>();
      final u = makeUpdater(server, platform, cache)..listenTo(events.stream);
      events.add(const SyncStatus(pending: 0, refused: 0, online: false));
      await pumpEventQueue();
      expect(server.latestCalls, 0);
      events.add(const SyncStatus(pending: 0, refused: 0, online: true));
      await pumpEventQueue();
      expect(server.latestCalls, 1);
      expect(u.info, isNotNull);
      events.add(const SyncStatus(pending: 0, refused: 0, online: true));
      await pumpEventQueue();
      expect(server.latestCalls, 1, reason: 'not due for 4 hours');
      u.dispose();
      await events.close();
    });

    test('a 404 (nothing published) or the update now installed removes the card', () async {
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(u.info, isNotNull);
      server.latestStatus = 404;
      await u.check();
      expect(u.info, isNull);
      server.latestStatus = 200;
      await u.check();
      expect(u.info, isNotNull);
      platform.versionCode = 3;
      final after = makeUpdater(server, platform, cache); // the app after the update
      await after.check();
      expect(after.info, isNull);
    });
  });

  group('update', () {
    test('downloads with progress, checks, deletes older downloads, opens the installer with the file in <cache>/updates', () async {
      updates().createSync(recursive: true);
      File(p.join(updates().path, 'imi-inspector-1.apk')).writeAsBytesSync([1, 2, 3]);
      File(p.join(updates().path, 'imi-inspector-3.apk.part')).writeAsBytesSync([4]);
      final u = makeUpdater(server, platform, cache);
      await u.check();
      final seen = <UpdatePhase>[];
      final pcts = <double>[];
      u.addListener(() {
        seen.add(u.phase);
        pcts.add(u.progress);
      });
      expect(await u.start(), UpdateStep.installerOpened);
      expect(seen, containsAllInOrder([UpdatePhase.downloading, UpdatePhase.verifying, UpdatePhase.ready]));
      expect(pcts.where((x) => x > 0 && x < 1), isNotEmpty, reason: 'progress shown on the way');
      expect(updateFiles(), ['imi-inspector-3.apk'], reason: 'older APKs and the unfinished file are gone');
      final file = File(p.join(updates().path, 'imi-inspector-3.apk'));
      expect(file.readAsBytesSync(), apk);
      expect(platform.installs, [file.path]);
      expect(u.message, updateInstallerOpenedText);
      final get = server.requests.last;
      expect(get.url.path, '/download/app-update.apk');
      expect(get.headers['Authorization'], 'Bearer pass-1');
      expect(get.headers['X-IMI-Phone-Page'], '2');
      expect(get.followRedirects, isFalse);
    });

    test('a SHA-256 that does not match is refused: deleted, never given to the installer', () async {
      server.apk = fakeApk(apk.length, 99); // same size, other bytes
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(await u.start(), UpdateStep.failed);
      expect(u.phase, UpdatePhase.failed);
      expect(u.message, updateMismatchText);
      expect(updateFiles(), isEmpty);
      expect(platform.installs, isEmpty);
    });

    test('a size that does not match is refused (shorter, longer, or another Content-Length)', () async {
      for (final setup in <void Function()>[
        () => server.apk = apk.sublist(0, apk.length - 1),
        () => server.apk = [...apk, 0],
        () => server.apkLength = apk.length + 10,
      ]) {
        server = FakeUpdateServer()
          ..latest = latestFor(apk)
          ..apk = apk;
        setup();
        final u = makeUpdater(server, platform, cache);
        await u.check();
        expect(await u.start(), UpdateStep.failed);
        expect(u.message, updateMismatchText);
        expect(updateFiles(), isEmpty);
      }
      expect(platform.installs, isEmpty);
    });

    test('a refused download (pass not accepted), no signal, an unverifiable server: plain words, Try again', () async {
      server.apkStatus = 401;
      var u = makeUpdater(server, platform, cache);
      await u.check();
      expect(await u.start(), UpdateStep.failed);
      expect(u.message, updateRefusedText(401));

      server.apkStatus = 200;
      expect(await u.start(), UpdateStep.installerOpened, reason: 'Try again works');

      platform.installs.clear();
      server = FakeUpdateServer()..latest = latestFor(apk);
      u = makeUpdater(server, platform, cache);
      await u.check();
      updates().deleteSync(recursive: true);
      server.offline = true;
      expect(await u.start(), UpdateStep.failed);
      expect(u.message, updateNoSignalText);
      expect(platform.installs, isEmpty);
      expect(untrustedServerText, isNotEmpty); // a pinning failure shows the app's usual words (lib/security/cert_pins.dart)
    });

    test('Android 8+ "Allow from this source" off: nothing is downloaded, the Allow screen is asked for', () async {
      platform.allowed = false;
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(await u.start(), UpdateStep.needsPermission);
      expect(server.apkCalls, 0);
      expect(u.phase, UpdatePhase.available);
      await u.openInstallSettings();
      expect(platform.settingsOpened, 1);
      platform.allowed = true;
      expect(await u.start(), UpdateStep.installerOpened);
    });

    test('never over a signature or a dialog: a download that ends then waits; Install later uses it without downloading again',
        () async {
      var safe = false;
      final u = makeUpdater(server, platform, cache)..safeToInstall = () => safe;
      await u.check();
      expect(await u.start(), UpdateStep.waiting);
      expect(u.phase, UpdatePhase.ready);
      expect(platform.installs, isEmpty);
      safe = true;
      expect(await u.start(), UpdateStep.installerOpened);
      expect(server.apkCalls, 1);
      expect(platform.installs, hasLength(1));
    });

    test('a checked download left by an earlier run is used again (after checking it), a damaged one is not', () async {
      updates().createSync(recursive: true);
      File(p.join(updates().path, 'imi-inspector-3.apk')).writeAsBytesSync(apk);
      final u = makeUpdater(server, platform, cache);
      await u.check();
      expect(await u.start(), UpdateStep.installerOpened);
      expect(server.apkCalls, 0);

      File(p.join(updates().path, 'imi-inspector-3.apk')).writeAsBytesSync(fakeApk(apk.length, 5));
      final u2 = makeUpdater(server, platform, cache);
      await u2.check();
      expect(await u2.start(), UpdateStep.installerOpened);
      expect(server.apkCalls, 1, reason: 'the damaged file was deleted and downloaded again');
      expect(File(p.join(updates().path, 'imi-inspector-3.apk')).readAsBytesSync(), apk);
    });

    test('Cancel stops the download, deletes what came, and Update works again', () async {
      final feed = StreamController<List<int>>();
      server.apkFeed = feed;
      final u = makeUpdater(server, platform, cache);
      await u.check();
      final going = u.start();
      await pumpEventQueue();
      feed.add(apk.sublist(0, 65536));
      await waitFor(() => u.received == 65536);
      expect(u.phase, UpdatePhase.downloading);
      expect(u.received, 65536);
      expect(await u.start(), UpdateStep.busy, reason: 'one download at a time');
      u.cancel();
      expect(await going, UpdateStep.cancelled);
      expect(u.phase, UpdatePhase.available);
      expect(updateFiles(), isEmpty);
      expect(platform.installs, isEmpty);
      await feed.close();

      server.apkFeed = null;
      expect(await u.start(), UpdateStep.installerOpened);
    });

    test('a download that stops (no byte for the stall time) fails with plain words and leaves nothing', () async {
      final feed = StreamController<List<int>>();
      server.apkFeed = feed;
      final u = makeUpdater(server, platform, cache, stall: const Duration(milliseconds: 200));
      await u.check();
      final going = u.start();
      await pumpEventQueue();
      feed.add(apk.sublist(0, 1000));
      expect(await going, UpdateStep.failed);
      expect(u.message, updateStalledText);
      expect(updateFiles(), isEmpty);
      await feed.close();
    });
  });

  test('clean-up at start: APKs of the installed version or older and unfinished files go; a newer one and everything else stay',
      () async {
    updates().createSync(recursive: true);
    for (final n in ['imi-inspector-1.apk', 'imi-inspector-2.apk', 'imi-inspector-3.apk', 'imi-inspector-3.apk.part', 'stray.tmp']) {
      File(p.join(updates().path, n)).writeAsBytesSync([0]);
    }
    final db = File(p.join(cache.path, 'imi.db'))..writeAsBytesSync([42]);
    final u = makeUpdater(server, platform, cache);
    await u.cleanUp();
    expect(updateFiles(), ['imi-inspector-3.apk']);
    expect(db.readAsBytesSync(), [42]);
  });

  test('KEEPING THE DATA: a whole update leaves the outbox, the days, the sign-in (pass) and every other file as they were', () async {
    // The phone: Ann signed in, a day open, one answer waiting in the outbox (the server is busy, 503).
    final fs = FakeServer();
    final store = MemoryKvStore();
    final imi = make(fs, store);
    await imi.init();
    await imi.signIn('ann', 'pw');
    final day = await imi.openDay('aaaaaaaa-0000-4000-8000-00000000000a', '2026-11-26');
    fs.syncStatus = 503;
    await imi.setAnswer(day.recordId, 'pre.facility', 'yes');
    // Let every sync the setup started finish, then stop the retry timer: nothing but the update runs during the comparison.
    for (var i = 0; i < 3; i++) {
      await pumpEventQueue();
      await imi.syncNow();
    }
    await imi.dispose();
    await pumpEventQueue();
    final pendingBefore = imi.lastSyncStatus!.pending;
    expect(pendingBefore, greaterThan(0));
    final storeBefore = Map<String, String>.from(store.data);
    final other = File(p.join(cache.path, 'flutter_engine_cache.bin'))..writeAsBytesSync([9, 9, 9]);

    // The update, with the app's own pass (ImiServicesImpl.pass), as wired in lib/ui/wiring.dart.
    final u = AppUpdater(
        api: server.api, pass: () => imi.pass, platform: platform, cacheDir: () async => cache, builtVersionCode: 2)
      ..safeToInstall = () => true;
    await u.cleanUp();
    await u.check();
    expect(await u.start(), UpdateStep.installerOpened);
    expect(server.requests.every((r) => r.headers['Authorization'] == 'Bearer tok-ann'), isTrue);

    expect(store.data, storeBefore, reason: 'outbox, days, sign-in: not one key changed or removed');
    expect(imi.session, isNotNull);
    expect(imi.pass, 'tok-ann');
    expect(imi.lastSyncStatus!.pending, pendingBefore);
    expect(other.readAsBytesSync(), [9, 9, 9]);
    expect(ApiClient.appUpdatePath, '/download/app-update.apk');
  });
}
