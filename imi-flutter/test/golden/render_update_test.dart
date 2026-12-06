// Pictures of the app update ("A new version is available") for looking at, as render_all_test.dart does for every screen: the card on
// the home screen and in the sidebar in each state, the slim rail, and the Allow screen. Real Poppins and Material Icons; no comparison.
//
//   flutter test test/golden/render_update_test.dart
//
// Output: build/golden_render/update/ (or IMI_GOLDEN_OUT/update/). INVENTED DATA ONLY.
import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/screens/allow_installs_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/update/app_updater.dart';
import 'package:material_ui/material_ui.dart';

import '../update/update_fakes.dart';
import 'render_all_test.dart' show Case, Rig, WriteOnlyComparator, loadFonts, pumpApp, rootKey, setUpCase, settle;

final apk = fakeApk(66 * 1024 * 1024 + 4321); // about the size of the real APK, so the MB figures read as they will

class URig extends Rig {
  final Directory cache = Directory.systemTemp.createTempSync('imi_update_render_');
  final server = FakeUpdateServer()
    ..latest = latestFor(apk, notes: 'Test update. The notifiable disease names come from the official list.')
    ..apk = apk;
  final platform = FakeUpdatePlatform();
  late final AppUpdater updates =
      AppUpdater(api: server.api, pass: () => 'pass-1', platform: platform, cacheDir: () async => cache, supportDir: () async => throw const FileSystemException('not in render tests'), builtVersionCode: 2)
        ..decline(3); // these frames show the card; the popup has its own frames
  @override
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true, updates: updates);
}

Future<URig> rig() async {
  final r = URig();
  addTearDown(() {
    try {
      r.cache.deleteSync(recursive: true);
    } catch (_) {}
  });
  await r.imi.signIn('thandiwe', 'pw');
  return r;
}

Future<void> shot(WidgetTester t, Case k, String name) async {
  await settle(t, 3);
  t.takeException();
  await expectLater(find.byKey(rootKey), matchesGoldenFile('update/${name}_${k.dir}${k.label.contains('dark') ? '_dark' : ''}.png'));
}

Future<void> _wait(bool Function() ok) async {
  final end = DateTime.now().add(const Duration(seconds: 20));
  while (!ok() && DateTime.now().isBefore(end)) {
    await Future<void>.delayed(const Duration(milliseconds: 10));
  }
}

/// Real time (file writes), at most 20 s, until [ok].
Future<void> until(WidgetTester t, bool Function() ok) => t.runAsync(() => _wait(ok));

/// Starts the update in real time (it writes files) and waits until [ok].
Future<void> startUntil(WidgetTester t, URig r, bool Function() ok, {void Function()? then, bool Function()? thenUntil}) =>
    t.runAsync(() async {
      unawaited(r.updates.start());
      await _wait(ok);
      if (then != null) {
        then();
        await _wait(thenUntil ?? () => true);
      }
    });

const phone = Case('phone', Size(390, 844));
const tablet = Case('tablet landscape (Lenovo)', Size(1280, 800));
const tabletDark = Case('tablet landscape dark', Size(1280, 800));
const railTablet = Case('split screen wide', Size(1000, 800));

void main() {
  setUpAll(() async {
    goldenFileComparator = WriteOnlyComparator();
    await loadFonts();
  });

  void each(String name, List<Case> cases, Future<void> Function(WidgetTester t, Case k) body) {
    for (final k in cases) {
      testWidgets('$name ${k.dir}${k.label.contains('dark') ? ' dark' : ''}', (t) async {
        setUpCase(t, k);
        if (k.label.contains('dark')) {
          t.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
          addTearDown(t.platformDispatcher.clearPlatformBrightnessTestValue);
        }
        await body(t, k);
      });
    }
  }

  each('available', [phone, tablet, tabletDark], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen());
    await shot(t, k, '1_available');
  });

  // The popup after a fresh sign-in (as the Veritas app's "Updating the app"), and its download.
  each('popup', [phone, tabletDark], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen(freshSignIn: true));
    await shot(t, k, '0_popup');
  });

  each('popup downloading', [phone], (t, k) async {
    final r = await rig();
    final feed = StreamController<List<int>>();
    r.server.apkFeed = feed;
    await pumpApp(t, r, const HomeScreen(freshSignIn: true));
    await t.tap(find.byKey(const Key('update-prompt-go')));
    await until(t, () => r.updates.phase == UpdatePhase.downloading);
    feed.add(apk.sublist(0, (apk.length * 0.45).round()));
    for (var i = 0; i < 50 && find.text('45%').evaluate().isEmpty; i++) {
      await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
      await t.pump(const Duration(milliseconds: 50));
    }
    await shot(t, k, '0_popup_downloading');
    r.updates.cancel();
    unawaited(feed.close());
    await until(t, () => !r.updates.busy);
  });

  each('drawer', [phone], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen());
    await t.tap(find.byTooltip('Open navigation menu'));
    await settle(t);
    await shot(t, k, '2_sidebar_drawer');
  });

  each('rail', [railTablet], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen());
    await shot(t, k, '3_sidebar_rail');
  });

  each('downloading', [phone, tablet], (t, k) async {
    final r = await rig();
    final feed = StreamController<List<int>>();
    r.server.apkFeed = feed;
    await pumpApp(t, r, const HomeScreen());
    await startUntil(t, r, () => r.updates.phase == UpdatePhase.downloading,
        then: () => feed.add(apk.sublist(0, (apk.length * 0.45).round())), thenUntil: () => r.updates.progress >= 0.44);
    await t.pump();
    await shot(t, k, '4_downloading');
    r.updates.cancel();
    await until(t, () => !r.updates.busy);
    unawaited(feed.close());
  });

  each('ready', [phone, tablet], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen());
    r.updates.safeToInstall = () => false; // finished while a day was open: waits for the home screen
    await until(t, () => r.updates.info != null);
    await startUntil(t, r, () => r.updates.phase == UpdatePhase.ready && !r.updates.busy);
    await t.pump();
    await shot(t, k, '5_ready_install');
  });

  each('installer', [phone], (t, k) async {
    final r = await rig();
    await pumpApp(t, r, const HomeScreen());
    await startUntil(t, r, () => r.platform.installs.isNotEmpty && !r.updates.busy);
    await t.pump();
    await shot(t, k, '6_installer_opened');
  });

  each('mismatch', [phone, tablet], (t, k) async {
    final r = await rig();
    r.server.apk = fakeApk(apk.length, 99); // the right size, other bytes
    await pumpApp(t, r, const HomeScreen());
    await startUntil(t, r, () => r.updates.phase == UpdatePhase.failed);
    await t.pump();
    await shot(t, k, '7_refused_mismatch');
  });

  each('allow', [phone, tablet, tabletDark], (t, k) async {
    final r = await rig();
    r.platform.allowed = false;
    await pumpApp(t, r, AllowInstallsScreen(updater: r.updates));
    await shot(t, k, '8_allow_installs');
    r.platform.allowed = true;
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await settle(t);
    await shot(t, k, '9_allow_installs_allowed');
  });
}
