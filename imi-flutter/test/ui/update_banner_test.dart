// The "A new version is available" card on the home screen and in the sidebar, the Allow screen, and the rule that Android's installer
// opens only over the bare home screen. The services are faked (FakeServices; the update files on a MockClient server; a fake Android
// side). INVENTED DATA ONLY.
import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/screens/allow_installs_screen.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/update/app_updater.dart';
import 'package:material_ui/material_ui.dart';

import '../update/update_fakes.dart';
import 'screens_test.dart' show Rig, settle, phone, tablet, tap, openToday;

final apk = fakeApk(200 * 1024);

class UpdateRig extends Rig {
  final server = FakeUpdateServer()
    ..latest = latestFor(apk)
    ..apk = apk;
  final platform = FakeUpdatePlatform();
  late final AppUpdater updates = AppUpdater(
    api: server.api,
    pass: () => imi.session == null ? null : 'pass-1',
    platform: platform,
    // No files in these widget tests: a download fails at once with the "could not save" words (the download itself is tested in
    // test/update/app_updater_test.dart).
    cacheDir: () async => throw const FileSystemException('no files in widget tests'),
    builtVersionCode: 2,
    supportDir: () async => throw const FileSystemException('no files in widget tests'),
  )..decline(3); // "Later" to 0.2.1 already: these tests are about the card (the popup: update_prompt_test.dart)
  @override
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true, updates: updates);
}

Future<UpdateRig> signedIn() async {
  final r = UpdateRig();
  await r.imi.signIn('inspector', 'pw');
  return r;
}

void main() {
  testWidgets('a newer version: the card on the home screen and in the sidebar, with the notes and Update', (t) async {
    phone(t);
    final r = await signedIn();
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(r.server.latestCalls, 1, reason: 'the home screen (after sign-in or unlock) asks for a check');
    expect(find.byKey(const Key('update-card')), findsOneWidget);
    expect(find.text('A new version (0.2.1) is available'), findsOneWidget);
    expect(find.text('Test update'), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('update-go')), matching: find.text('Update')), findsOneWidget);
    // The rest of the home screen is all still there (the card blocks nothing).
    expect(find.byKey(const Key('open-PR-ALPHA')), findsOneWidget);

    await t.tap(find.byTooltip('Open navigation menu'));
    await settle(t);
    expect(find.byKey(const Key('sidebar-update-card')), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('sidebar-update-card')), matching: find.text('A new version (0.2.1) is available')),
        findsOneWidget);
    expect(find.byKey(const Key('sidebar-update-go')), findsOneWidget);
  });

  testWidgets('tablet: the card in the permanent sidebar; the icon in the slim rail', (t) async {
    tablet(t); // 1280 x 800: the full sidebar
    final r = await signedIn();
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(find.byKey(const Key('update-card')), findsOneWidget);
    expect(find.byKey(const Key('sidebar-update-card')), findsOneWidget);

    t.view.physicalSize = const Size(2000, 1600); // 1000 x 800: the rail
    await settle(t);
    expect(find.byKey(const Key('sidebar-update-card')), findsNothing);
    expect(find.byKey(const Key('sidebar-update')), findsOneWidget);
    expect(find.byTooltip('A new version (0.2.1) is available: tap to update'), findsOneWidget);
  });

  testWidgets('no newer version, or no answer from the server: no card anywhere, nothing else changes', (t) async {
    tablet(t);
    for (final setup in <void Function(UpdateRig)>[
      (r) => r.server.latest = latestFor(apk, code: 2, name: '0.2.0'), // this very version
      (r) => r.server.latest = latestFor(apk, code: 1, name: '0.1.0'), // older
      (r) => r.server.latestStatus = 401, // pass refused by nginx
      (r) => r.server.latestStatus = 302,
      (r) => r.server.latest = '<html>not JSON</html>',
      (r) => r.server.offline = true, // no signal
    ]) {
      final r = await signedIn();
      setup(r);
      await t.pumpWidget(const SizedBox()); // a fresh app each time
      await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
      await settle(t);
      expect(r.server.latestCalls, 1);
      expect(find.byKey(const Key('update-card')), findsNothing);
      expect(find.byKey(const Key('sidebar-update-card')), findsNothing);
      expect(find.byKey(const Key('sidebar-update')), findsNothing);
      expect(find.textContaining('new version'), findsNothing);
      expect(find.byKey(const Key('open-PR-ALPHA')), findsOneWidget);
      expect(t.takeException(), isNull);
    }
  });

  testWidgets('Update with "Allow from this source" off: the Allow screen, Open settings, back allowed: Update', (t) async {
    phone(t);
    final r = await signedIn();
    r.platform.allowed = false;
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    await tap(t, find.byKey(const Key('update-go')));
    expect(find.byType(AllowInstallsScreen), findsOneWidget);
    expect(find.text('Allow IMI Inspector to install updates'), findsOneWidget);
    expect(find.text('Switch on "Allow from this source", then come back and tap Update again.'), findsOneWidget);
    expect(r.server.apkCalls, 0, reason: 'nothing is downloaded before Android allows the install');

    await tap(t, find.byKey(const Key('allow-open-settings')));
    expect(r.platform.settingsOpened, 1);

    // The person switches it on in Android's settings and comes back to the app.
    r.platform.allowed = true;
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await settle(t);
    expect(find.byKey(const Key('allow-done')), findsOneWidget);
    await tap(t, find.byKey(const Key('allow-update')));
    await settle(t);
    expect(find.byType(AllowInstallsScreen), findsNothing);
    expect(find.byType(HomeScreen), findsOneWidget);
    // The update went on (here the widget test has no files, so it stops with plain words; Try again is offered).
    expect(find.byKey(const Key('update-message')), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('update-go')), matching: find.text('Try again')), findsOneWidget);
    expect(r.platform.installs, isEmpty);
  });

  testWidgets('Not now on the Allow screen goes back, the card stays', (t) async {
    phone(t);
    final r = await signedIn();
    r.platform.allowed = false;
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    await tap(t, find.byKey(const Key('update-go')));
    await tap(t, find.byKey(const Key('allow-not-now')));
    await settle(t);
    expect(find.byType(AllowInstallsScreen), findsNothing);
    expect(find.byKey(const Key('update-card')), findsOneWidget);
  });

  testWidgets('downloading: progress and Cancel on the card; Cancel brings Update back', (t) async {
    phone(t);
    final cache = Directory.systemTemp.createTempSync('imi_update_widget_');
    addTearDown(() => cache.deleteSync(recursive: true));
    final r = await signedIn();
    final feed = StreamController<List<int>>();
    r.server.apkFeed = feed;
    final u = AppUpdater(
        api: r.server.api,
        pass: () => 'pass-1',
        platform: r.platform,
        cacheDir: () async => cache,
        supportDir: () async => throw const FileSystemException('no files in widget tests'),
        builtVersionCode: 2)
      ..decline(3); // the card, not the popup (update_prompt_test.dart)
    final bundle = ServiceBundle(imi: r.imi, pin: r.pin, rules: const MorningRulesImpl(), fake: true, updates: u);
    await t.pumpWidget(ImiApp(services: bundle, home: const HomeScreen()));
    await settle(t);
    await t.runAsync(() async {
      unawaited(u.start());
      final until = DateTime.now().add(const Duration(seconds: 5));
      while (u.phase != UpdatePhase.downloading && DateTime.now().isBefore(until)) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
      feed.add(apk.sublist(0, apk.length ~/ 2));
      while (u.received == 0 && DateTime.now().isBefore(until)) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
    });
    await t.pump();
    expect(find.byKey(const Key('update-progress')), findsOneWidget);
    expect(find.text('Downloading the update: 0.1 MB of 0.2 MB'), findsOneWidget);
    expect(find.byKey(const Key('update-cancel')), findsOneWidget);
    expect(find.byKey(const Key('update-go')), findsNothing);

    await t.tap(find.byKey(const Key('update-cancel')));
    await t.runAsync(() async {
      final until = DateTime.now().add(const Duration(seconds: 5));
      while (u.busy && DateTime.now().isBefore(until)) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
    });
    await t.pump();
    expect(u.phase, UpdatePhase.available);
    expect(find.byKey(const Key('update-cancel')), findsNothing);
    expect(find.byKey(const Key('update-go')), findsOneWidget);
    expect(r.platform.installs, isEmpty);
    unawaited(feed.close());
  });

  testWidgets('safe to install only over the bare home screen: not with a dialog open, not under a day (or signature) screen', (t) async {
    phone(t);
    final r = await signedIn();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    final safe = r.updates.safeToInstall!;
    expect(safe(), isTrue);

    final ctx = t.element(find.byType(HomeScreen));
    unawaited(showDialog<void>(context: ctx, builder: (_) => const AlertDialog(content: Text('a dialog'))));
    await settle(t);
    expect(safe(), isFalse, reason: 'a dialog is open');
    Navigator.of(ctx).pop();
    await settle(t);
    expect(safe(), isTrue);

    unawaited(Navigator.of(ctx).push(MaterialPageRoute<void>(builder: (_) => DayScreen(recordId: rid))));
    await settle(t);
    expect(safe(), isFalse, reason: 'a day screen (the Morning, the signature) is in front');
    Navigator.of(ctx).pop();
    await settle(t);
    expect(safe(), isTrue);

    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    expect(safe(), isFalse, reason: 'the app is in the background');
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    expect(safe(), isTrue);
  });
}
