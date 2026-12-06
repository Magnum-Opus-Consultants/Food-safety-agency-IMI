// The update popup (as the FSA Inspector (Veritas) app's "Updating the app"): after a sign-in or an unlock a newer version is offered
// in a popup, Later or Update now, the download runs in the popup, then Android's installer opens over the home screen. "Later" holds
// for that version after an unlock; a fresh sign-in asks again. The services are faked (FakeServices; the update files on a MockClient
// server; a fake Android side). INVENTED DATA ONLY.
import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/update/app_updater.dart';
import 'package:material_ui/material_ui.dart';

import '../update/update_fakes.dart';
import 'screens_test.dart' show Rig, settle, phone, tap;

final apk = fakeApk(200 * 1024);

class PromptRig extends Rig {
  PromptRig({Directory? cache}) : _cache = cache; // ignore: prefer_initializing_formals
  final Directory? _cache;
  final server = FakeUpdateServer()
    ..latest = latestFor(apk)
    ..apk = apk;
  final platform = FakeUpdatePlatform();
  late final AppUpdater updates = AppUpdater(
    api: server.api,
    pass: () => imi.session == null ? null : 'pass-1',
    platform: platform,
    cacheDir: () async => _cache ?? (throw const FileSystemException('no files in this widget test')),
    supportDir: () async => throw const FileSystemException('no files in this widget test'),
    builtVersionCode: 2,
  );
  @override
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true, updates: updates);
}

Future<PromptRig> signedIn({Directory? cache}) async {
  final r = PromptRig(cache: cache);
  await r.imi.signIn('inspector', 'pw');
  return r;
}

final prompt = find.byKey(const Key('update-prompt'));

/// Real time for the file work, fake frames for the screen, until [ok].
Future<void> until(WidgetTester t, bool Function() ok, {int rounds = 150}) async {
  for (var i = 0; i < rounds && !ok(); i++) {
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await t.pump(const Duration(milliseconds: 100));
  }
}

void main() {
  testWidgets('a fresh sign-in with a newer version: the popup by itself, the version and notes; Later closes it, the card stays',
      (t) async {
    phone(t);
    final r = await signedIn();
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(freshSignIn: true)));
    await settle(t);
    expect(prompt, findsOneWidget);
    expect(find.text('Updating the app'), findsOneWidget);
    expect(find.text('A newer version of IMI Inspector is ready: 0.2.1.'), findsOneWidget);
    expect(find.descendant(of: prompt, matching: find.text('Test update')), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('update-prompt-go')), matching: find.text('Update now')), findsOneWidget);
    expect(r.server.apkCalls, 0, reason: 'nothing is downloaded before Update now');

    await tap(t, find.byKey(const Key('update-prompt-later')));
    await settle(t);
    expect(prompt, findsNothing);
    expect(find.byKey(const Key('update-card')), findsOneWidget, reason: 'the card still offers the update');
    expect(await r.updates.declinedVersion(), 3);
    expect(t.takeException(), isNull);
  });

  testWidgets('an unlock: asked once; after Later not again for that version; a fresh sign-in asks again; a newer version asks',
      (t) async {
    phone(t);
    final r = await signedIn();
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(prompt, findsOneWidget, reason: 'nothing answered yet: an unlock asks too');
    await tap(t, find.byKey(const Key('update-prompt-later')));
    await settle(t);

    // The phone is locked and unlocked (a new home screen, the check a minute later).
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(key: ValueKey('unlock-2'))));
    await settle(t);
    expect(prompt, findsNothing, reason: '"Later" holds for 0.2.1 after an unlock');
    expect(find.byKey(const Key('update-card')), findsOneWidget);

    // Signing in again with the password asks again.
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(key: ValueKey('signin-2'), freshSignIn: true)));
    await settle(t);
    expect(prompt, findsOneWidget, reason: 'a fresh sign-in always asks');
    await tap(t, find.byKey(const Key('update-prompt-later')));
    await settle(t);

    // A newer version is published: an unlock asks for it.
    final apk2 = fakeApk(210 * 1024, 9);
    r.server
      ..latest = latestFor(apk2, code: 4, name: '0.2.2')
      ..apk = apk2;
    await r.updates.check();
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(key: ValueKey('unlock-3'))));
    await settle(t);
    expect(prompt, findsOneWidget);
    expect(find.text('A newer version of IMI Inspector is ready: 0.2.2.'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('no newer version (or nobody signed in): no popup', (t) async {
    phone(t);
    final r = await signedIn();
    r.server.latest = latestFor(apk, code: 2, name: '0.2.0');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(freshSignIn: true)));
    await settle(t);
    expect(prompt, findsNothing);
    expect(find.byKey(const Key('update-card')), findsNothing);
  });

  testWidgets('Update now with installs not allowed: the words and Allow installs (Android settings); then Try again goes on',
      (t) async {
    phone(t);
    final r = await signedIn();
    r.platform.allowed = false;
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(freshSignIn: true)));
    await settle(t);
    await tap(t, find.byKey(const Key('update-prompt-go')));
    expect(find.byKey(const Key('update-prompt-permission')), findsOneWidget);
    expect(r.server.apkCalls, 0, reason: 'nothing is downloaded before Android allows the install');
    await tap(t, find.byKey(const Key('update-prompt-allow')));
    expect(r.platform.settingsOpened, 1);
    expect(find.descendant(of: find.byKey(const Key('update-prompt-go')), matching: find.text('Try again')), findsOneWidget);

    // Allowed in Android's settings; Try again: the download starts (this test has no files, so it stops with plain words, in the popup).
    r.platform.allowed = true;
    await tap(t, find.byKey(const Key('update-prompt-go')));
    await settle(t);
    expect(prompt, findsOneWidget);
    expect(find.byKey(const Key('update-prompt-message')), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('update-prompt-go')), matching: find.text('Try again')), findsOneWidget);
    expect(r.platform.installs, isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Update now: the download in the popup, checked; the popup closes and Android\'s installer opens over the home screen',
      (t) async {
    phone(t);
    final cache = Directory.systemTemp.createTempSync('imi_update_prompt_');
    addTearDown(() => cache.deleteSync(recursive: true));
    final r = await signedIn(cache: cache);
    final feed = StreamController<List<int>>();
    r.server.apkFeed = feed;
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen(freshSignIn: true)));
    await settle(t);
    expect(prompt, findsOneWidget);

    await t.tap(find.byKey(const Key('update-prompt-go')));
    await until(t, () => r.updates.phase == UpdatePhase.downloading);
    feed.add(apk.sublist(0, apk.length ~/ 2));
    // The piece is written to the file, then the popup shows the new percentage.
    await until(t, () => find.text('50%').evaluate().isNotEmpty);
    expect(find.byKey(const Key('update-prompt-progress')), findsOneWidget);
    expect(find.text('50%'), findsOneWidget);
    expect(find.byKey(const Key('update-prompt-cancel')), findsOneWidget, reason: 'Cancel instead of Later while downloading');

    feed.add(apk.sublist(apk.length ~/ 2));
    unawaited(feed.close());
    await until(t, () => r.platform.installs.isNotEmpty);
    await settle(t);
    expect(prompt, findsNothing, reason: 'the popup closes so the installer opens over the bare home screen');
    expect(r.platform.installs, hasLength(1));
    expect(r.platform.installs.single, endsWith('imi-inspector-3.apk'));
    expect(find.byType(HomeScreen), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
