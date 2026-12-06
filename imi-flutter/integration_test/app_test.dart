// ON-DEVICE integration test of the IMI Inspector app (debug build) against the live test site, practice account (invented data).
//
//   IMI_QA_SCREENSHOTS=1 flutter test integration_test/app_test.dart -d <serial> --dart-define=IT_MODE=full --dart-define=IT_SIZE=landscape
//
// IT_MODE=full     the whole flow on PR-CHARLIE's day (sign-in errors, PIN, Morning, decision, NCs, CARs, End of day, sign out,
//                  PIN again with wrong PINs, auto-lock after 65 s in the background: the host presses HOME on "IT_MARKER HOME_NOW").
// IT_MODE=sizes    the screens tour at the current device size (own PR-CHARLIE shift "IT <size> <tag>").
// IT_MODE=offline  an own PR-CHARLIE shift; on "IT_MARKER OFFLINE_NOW" the host turns the wifi off for a while (scheduled on the device).
// Screenshots: <external files>/it/<size>_<nn>_<step>.png on the device. A summary: IT_RESULT lines and <size>_result.txt.
@Timeout(Duration(minutes: 45))
library;

import 'package:flutter/scheduler.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/security/auto_lock.dart' show imiNavigatorKey;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/model.dart';
import 'package:imi_inspector/ui/screens/boot_screen.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/widgets/common.dart' show imiSidebarChoice;
import 'package:imi_inspector/ui/wiring.dart';
import 'package:imi_inspector/ui/words.dart' show todaySa;
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import 'it_helpers.dart';

const mode = String.fromEnvironment('IT_MODE', defaultValue: 'full');
const sizeLabel = String.fromEnvironment('IT_SIZE', defaultValue: 'landscape');
const login = 'Ethan';
const password = String.fromEnvironment('IMI_E2E_PW'); // --dart-define=IMI_E2E_PW=...; never in the source
const pin = '1234';

late ItRun r;
late ServiceBundle sv;
ImiServices get imi => sv.imi;

bool get wide => r.t.view.physicalSize.width / r.t.view.devicePixelRatio >= 840;

Finder k(String key) => find.byKey(Key(key));

// ---------------------------------------------------------------- sign-in and PIN

Future<void> enterPin(String digits) async {
  for (final d in digits.split('')) {
    await r.tapKey('pin-key-$d');
  }
  await r.tapKey('pin-ok');
  await r.pumpFor(const Duration(milliseconds: 600));
}

String pinTitle() => (r.t.widget<Text>(k('pin-title')).data ?? '');

Future<void> signIn({bool screenshot = true}) async {
  await r.waitFind(k('login'), timeout: const Duration(seconds: 60));
  await r.type(k('login'), login);
  await r.type(k('password'), password);
  if (screenshot) await r.shot('signin_filled');
  await r.tapKey('sign-in-go');
  await r.waitUntil(() => k('pin-title').evaluate().isNotEmpty || k('sign-in-alert').evaluate().isNotEmpty,
      timeout: const Duration(seconds: 90), what: 'the PIN screen after sign-in');
  if (k('sign-in-alert').evaluate().isNotEmpty) {
    // Never retry a refused sign-in (the server locks the login after 5 wrong passwords).
    throw StateError('sign-in refused: ${r.textsUnder(k('sign-in-alert'))}');
  }
}

Future<void> choosePin() async {
  expect(pinTitle(), 'Choose a PIN');
  await r.shot('pin_choose');
  await enterPin(pin);
  await r.waitUntil(() => pinTitle() == 'Type the PIN again', what: '"Type the PIN again"');
  await enterPin(pin);
  await r.waitFind(find.text('Your abattoirs'), timeout: const Duration(seconds: 60), what: 'home');
}

/// From wherever the app booted to the home screen (sign-in, choose PIN, or enter PIN), with screenshots of each.
Future<void> reachHome() async {
  final end = DateTime.now().add(const Duration(seconds: 90));
  while (k('login').evaluate().isEmpty && k('pin-title').evaluate().isEmpty && find.text('Your abattoirs').evaluate().isEmpty) {
    if (DateTime.now().isAfter(end)) throw StateError('the app did not leave the boot screen');
    await r.pumpFor(const Duration(milliseconds: 300));
  }
  if (k('login').evaluate().isNotEmpty) {
    await r.shot('signin');
    await signIn();
  }
  if (k('pin-title').evaluate().isNotEmpty) {
    if (pinTitle() == 'Enter your PIN') {
      await r.shot('pin_enter');
      await enterPin(pin);
      await r.waitFind(find.text('Your abattoirs'), timeout: const Duration(seconds: 60), what: 'home');
    } else {
      await choosePin();
    }
  }
}

/// "All sent": the sync chip when the screen has one (text, or the cloud-done icon on a narrow phone), else the services' status.
bool allSentNow() {
  if (k('sync-chip').evaluate().isNotEmpty) {
    return r.chipText().contains('All sent') || (!wideChip() && r.chipText().isEmpty && _iconAllSent());
  }
  final s = imi.lastSyncStatus;
  return s != null && s.online && s.pending == 0 && s.refused == 0;
}

Future<void> waitAllSent({Duration timeout = const Duration(seconds: 30)}) =>
    r.waitUntil(allSentNow, timeout: timeout, what: '"All sent" (chip now "${r.chipText()}", status pending ${imi.lastSyncStatus?.pending})');

bool wideChip() => r.t.view.physicalSize.width / r.t.view.devicePixelRatio >= 480;

/// On a narrow phone the chip shows only its icon: All sent = the cloud_done icon.
bool _iconAllSent() =>
    find.descendant(of: k('sync-chip'), matching: find.byIcon(Icons.cloud_done_outlined)).evaluate().isNotEmpty;

Future<void> backToHome() async {
  imiNavigatorKey.currentState!.popUntil((route) => route.isFirst);
  await r.waitFind(find.text('Your abattoirs'), what: 'home');
}

Future<void> back() async {
  await r.t.pageBack();
  await r.pumpFor(const Duration(milliseconds: 500));
}

Future<void> openSidebarIfDrawer() async {
  if (wide) return;
  await r.tap(find.byTooltip('Open navigation menu'), what: 'the menu button');
  await r.pumpFor(const Duration(milliseconds: 500));
}

Future<void> signOutConfirmed() async {
  await backToHome();
  await openSidebarIfDrawer();
  await r.tapKey('sign-out');
  await r.waitFind(k('sign-out-yes'));
  await r.shot('signout_confirm');
  await r.tapKey('sign-out-yes');
  await r.waitFind(k('login'), timeout: const Duration(seconds: 30), what: 'the sign-in screen after sign out');
}

// ---------------------------------------------------------------- the day and the Morning

String currentRid() => r.t.widget<DayScreen>(find.byType(DayScreen).first).recordId;

Future<void> openDayScreen(String rid) async {
  imiNavigatorKey.currentState!.push(MaterialPageRoute(builder: (_) => DayScreen(recordId: rid)));
  await r.waitFind(k('part-morning'), timeout: const Duration(seconds: 60), what: 'the day screen');
}

Future<Map<String, Map<String, dynamic>>> expectedAnswers(String rid) async {
  final form = await imi.formFor(rid);
  expect(form, isNotNull, reason: 'the day\'s form is on the device');
  final d = await imi.day(rid);
  return validMorningAnswers(form!, (d.data['chillers'] as num?)?.toInt() ?? 1, form['settings'] as Map?);
}

Future<List<FormSection>> sectionsOf(String rid) async {
  final f = FormDef.parse(await imi.formFor(rid))!;
  return f.sections(f.morningItems);
}

Future<void> waitSaved(String rid, String key, Map want) => r.waitUntil(() async => hasAll((await valuesOf(imi, rid))[key], want),
    timeout: const Duration(seconds: 15), what: 'answer $key = $want saved');

Future<void> pickSection(String name) async {
  await r.tapKey('sec-$name');
  await r.pumpFor(const Duration(milliseconds: 400));
}

/// Answers one section through the screen, as a person would, and checks every answer was saved on the device.
Future<void> answerSection(String rid, FormSection s, Map<String, Map<String, dynamic>> want, {bool limitCheck = false}) async {
  final chillers = ((await imi.day(rid)).data['chillers'] as num?)?.toInt() ?? 1;
  // Choices and yes/no first (a chiller's limit depends on Fresh/Frozen), readings after.
  for (final it in s.items.where((i) => i.kind == 'yes_no' || i.kind == 'choice')) {
    final slots = it.perChiller ? [for (var n = 1; n <= chillers; n++) n] : [1];
    for (final n in slots) {
      final w = want['${it.key}#$n']!;
      final key = it.perChiller ? 'ch$n-${it.key}-${w['answer']}' : '${it.kind == 'yes_no' ? 'yn' : 'ch'}-${it.key}-${w['answer']}';
      await r.tapKey(key);
      await waitSaved(rid, '${it.key}#$n', w);
    }
  }
  for (final it in s.items.where((i) => i.kind == 'reading')) {
    if (it.perChiller) {
      for (var n = 1; n <= chillers; n++) {
        final w = want['${it.key}#$n']!;
        if (limitCheck && n == 1) {
          // A deliberately out-of-limit reading must show the red over-the-limit line; then it is corrected.
          final lim = (it.limitVariants?['limits'] as Map?)?['Fresh'] ?? it.limit;
          final bad = it.direction == 'max' ? (num.parse('$lim') + 5).toString() : (num.parse('$lim') - 5).toString();
          await r.typeKey('ch$n-temp', bad);
          await waitSaved(rid, '${it.key}#$n', {'value': bad});
          final over = find.textContaining(it.direction == 'max' ? 'Over the limit' : 'Below the limit');
          await r.waitFind(over, timeout: const Duration(seconds: 10), what: 'the red over-the-limit text for $bad');
          final txt = r.t.widget<Text>(over.first);
          r.note('out-of-limit reading $bad shows: "${txt.data}" (colour ${txt.style?.color})');
          await r.t.ensureVisible(over.first);
          await r.shot('morning_over_limit');
        }
        await r.typeKey('ch$n-temp', w['value'].toString());
        await waitSaved(rid, '${it.key}#$n', w);
        if (limitCheck && n == 1) {
          await r.waitGone(find.textContaining('Over the limit'), timeout: const Duration(seconds: 10));
          expect(find.textContaining('OK: ${w['value']}'), findsWidgets);
        }
      }
    } else {
      for (var slot = 1; want.containsKey('${it.key}#$slot'); slot++) {
        final w = want['${it.key}#$slot']!;
        if (w.containsKey('number')) {
          await r.typeKey('${it.key}#$slot-no', w['number'].toString());
          await waitSaved(rid, '${it.key}#$slot', {'number': w['number']});
        }
        await r.typeKey('${it.key}#$slot-t', w['value'].toString());
        await waitSaved(rid, '${it.key}#$slot', w);
      }
    }
  }
  for (final it in s.items.where((i) => i.kind == 'lot')) {
    final w = want['${it.key}#1']!;
    final key = '${it.key}#1';
    await r.typeKey('lot-lot-1', w['lot'].toString());
    await waitSaved(rid, key, {'lot': w['lot']});
    if (it.lotFields.contains('species')) {
      await r.tapKey('lot-sp-1-${w['species']}');
      await waitSaved(rid, key, {'species': w['species']});
    }
    for (final f in ['insp', 'doa', 'dip', 'em', if (it.lotFields.contains('lk')) 'lk', 'fit']) {
      await r.typeKey('lot-$f-1', w[f].toString());
      await waitSaved(rid, key, {f: w[f]});
    }
    for (final f in ['permits', 'procedures']) {
      if (!it.lotFields.contains(f)) continue;
      await r.tapKey('lot-$f-1-${w[f]}');
      await waitSaved(rid, key, {f: w[f]});
    }
  }
  for (final it in s.items.where((i) => i.kind == 'notifiable')) {
    await r.tapKey('notif-none');
    await waitSaved(rid, '${it.key}#1', {'status': 'none'});
  }
  for (final it in s.items.where((i) => !const ['yes_no', 'choice', 'reading', 'lot', 'notifiable'].contains(i.kind))) {
    r.note('item ${it.key} of kind ${it.kind} not answered by the test');
  }
}

/// Answers the remaining items straight through the services (fast; used by the size runs after two sections by hand).
Future<void> answerRestDirect(String rid, Map<String, Map<String, dynamic>> want) async {
  final have = await valuesOf(imi, rid);
  for (final e in want.entries) {
    if (!hasAll(have[e.key], e.value)) await imi.setAnswer(rid, e.key, e.value);
  }
}

Future<void> recordMay() async {
  await pickSection('Decision');
  await r.waitFind(k('dec-may'));
  if (k('still-missing').evaluate().isNotEmpty) {
    throw StateError('Decision still missing: ${r.textsUnder(k('still-missing'))}');
  }
  expect(k('complete'), findsOneWidget);
  await r.shot('decision_before');
  await r.tapKey('dec-may');
  await r.tapKey('dec-record');
  await r.waitUntil(() => k('decision-now').evaluate().isNotEmpty && r.textsUnder(k('decision-now')).contains('Slaughter MAY commence'),
      what: 'the recorded MAY shown');
  await r.shot('decision_recorded');
}

Future<void> signPad() async {
  final pad = k('sig-pad');
  await r.waitFind(pad);
  await r.t.ensureVisible(pad);
  await r.pumpFor(const Duration(milliseconds: 300));
  final box = r.t.getRect(pad);
  final g = await r.t.startGesture(box.centerLeft + const Offset(30, 0));
  for (var i = 0; i < 24; i++) {
    await g.moveBy(Offset(box.width / 40, (i.isEven ? -1 : 1) * 28));
    await r.t.pump(const Duration(milliseconds: 16));
  }
  await g.up();
  await r.pumpFor(const Duration(milliseconds: 300));
}

Future<void> raiseNc(String level, String area, String cat, String desc, {String? imm, bool save = true, String shotName = ''}) async {
  await r.tapKey('raise-nc');
  await r.waitFind(k('sev-Minor'));
  await r.tapKey('sev-$level');
  await r.tapKey('area-$area');
  await r.tapKey('cat-$cat');
  await r.typeKey('nc-desc', desc);
  if (imm != null) await r.typeKey('nc-imm', imm);
  if (shotName.isNotEmpty) {
    await r.t.ensureVisible(k('sev-Minor'));
    await r.shot('${shotName}_top');
    await r.t.ensureVisible(k('nc-save'));
    await r.shot('${shotName}_bottom');
  }
  if (!save) {
    await r.tap(find.byTooltip('Close without saving'));
    await r.waitGone(k('sev-Minor'));
    return;
  }
  await r.tapKey('nc-save');
  await r.waitGone(k('nc-save'), timeout: const Duration(seconds: 20), what: 'the NC sheet closing after Save');
}

Future<void> expectNothingRefused(String what) async {
  final na = await imi.notAccepted();
  if (na.isNotEmpty) {
    final lines = na.map((n) => '${(n['message'] as Map?)?['type']}=${n['reason_code']} "${n['sentence']}"').join('; ');
    r.note('REFUSED after $what: $lines');
    fail('refused by the server after $what: $lines');
  }
}

// ---------------------------------------------------------------- the test

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  binding.framePolicy = LiveTestWidgetsFlutterBindingFramePolicy.fullyLive;

  testWidgets('IMI Inspector on device: $mode at $sizeLabel', (t) async {
    r = ItRun(sizeLabel, t);
    sv = buildServices();
    imiSidebarChoice.value = null;
    await t.pumpWidget(ImiApp(services: sv));
    r.installErrorCollector();
    final view = t.view;
    r.log('mode=$mode view ${view.physicalSize} dpr ${view.devicePixelRatio} logical ${view.physicalSize / view.devicePixelRatio} '
        'textScale ${t.platformDispatcher.textScaleFactor} wide=$wide');
    try {
      if (mode == 'full') {
        await fullFlow();
      } else if (mode == 'sizes') {
        await sizesFlow();
      } else {
        await offlineFlow();
      }
    } finally {
      await r.writeSummary();
      r.restoreErrorHandler();
    }
    final failed = r.results.where((s) => s.startsWith('FAIL')).toList();
    expect(r.errors, isEmpty, reason: 'FlutterErrors:\n${r.errors.join('\n')}');
    expect(failed, isEmpty, reason: failed.join('\n'));
  });
}

Future<void> fullFlow() async {
  late String rid;
  late Map<String, Map<String, dynamic>> want;
  late List<FormSection> secs;

  // The server locks a login after 5 wrong passwords: this step runs only when asked (IT_WRONGPW=1), once per day at most.
  if (const bool.fromEnvironment('IT_WRONGPW')) {
    await r.run('1 wrong password once: plain error', () async {
      await r.waitFind(k('login'), timeout: const Duration(seconds: 90), what: 'sign-in screen (clean start)');
      await r.shot('signin');
      await r.type(k('login'), login);
      await r.type(k('password'), 'it-wrong-password-once');
      await r.tapKey('sign-in-go');
      // The error is a notice under the button (sign-in-msg) or, in the newer screen, a dialog (sign-in-alert).
      await r.waitUntil(() {
        final m = k('sign-in-msg');
        return k('sign-in-alert').evaluate().isNotEmpty || (m.evaluate().isNotEmpty && !r.textsUnder(m).contains('Signing in'));
      }, timeout: const Duration(seconds: 45), what: 'the sign-in error');
      final alert = k('sign-in-alert').evaluate().isNotEmpty;
      final msg = r.textsUnder(alert ? k('sign-in-alert') : k('sign-in-msg'));
      r.note('wrong-password message: "$msg"');
      await r.shot('signin_wrong_password');
      expect(plainProblems(msg), isEmpty, reason: 'not plain: "$msg"');
      expect(k('pin-title'), findsNothing);
      if (alert) await r.tapKey('sign-in-alert-ok');
    });
  }

  await r.run('2 correct sign-in', () => signIn());
  await r.run('3 choose PIN 1234 twice', choosePin);

  await r.run('4 home: 3 abattoirs and All sent within 30 s', () async {
    final cards = find.byWidgetPredicate((w) => w.key is ValueKey<String> && (w.key as ValueKey<String>).value.startsWith('ab-'));
    await r.waitFind(k('ab-PR-CHARLIE'), timeout: const Duration(seconds: 20));
    final codes = cards.evaluate().map((e) => (e.widget.key as ValueKey<String>).value).toList();
    r.note('home cards: $codes');
    expect(codes.toSet(), {'ab-PR-ALPHA', 'ab-PR-BRAVO', 'ab-PR-CHARLIE'});
    final t0 = DateTime.now();
    await waitAllSent(timeout: const Duration(seconds: 30));
    r.note('"All sent" after ${DateTime.now().difference(t0).inMilliseconds} ms on home');
    await r.shot('home');
  });

  await r.run('5 sidebar collapse then expand', () async {
    if (!wide) {
      await openSidebarIfDrawer();
      await r.shot('home_drawer');
      await r.t.tapAt(Offset(r.t.view.physicalSize.width / r.t.view.devicePixelRatio - 20, 300));
      await r.pumpFor(const Duration(milliseconds: 500));
      return;
    }
    expect(k('sidebar-name'), findsOneWidget, reason: 'full sidebar on a wide screen');
    await r.tapKey('sidebar-toggle');
    await r.pumpFor(const Duration(milliseconds: 500));
    expect(k('sidebar-name'), findsNothing, reason: 'rail after collapse');
    await r.shot('home_sidebar_collapsed');
    await r.tapKey('sidebar-toggle');
    await r.pumpFor(const Duration(milliseconds: 500));
    expect(k('sidebar-name'), findsOneWidget, reason: 'full sidebar after expand');
    await r.shot('home_sidebar_expanded');
  });

  await r.run('6 open PR-CHARLIE day', () async {
    await r.tapKey('open-PR-CHARLIE');
    await r.waitFind(k('part-morning'), timeout: const Duration(seconds: 60));
    rid = currentRid();
    r.note('PR-CHARLIE record $rid');
    await waitAllSent(timeout: const Duration(seconds: 45));
    await r.pumpFor(const Duration(seconds: 1));
    final d = await imi.day(rid);
    r.note('day line: ${r.textsUnder(k('day-line'))}; values on device before: ${(d.data['values'] as Map?)?.keys.toList()}');
    await r.shot('day');
  });

  await r.run('7 Morning: every section answered validly (with an out-of-limit check)', () async {
    await r.tapKey('part-morning');
    await r.waitFind(k('sec-Decision'));
    want = await expectedAnswers(rid);
    secs = await sectionsOf(rid);
    r.note('sections: ${secs.map((s) => s.name).toList()}; ${want.length} answers to give');
    for (final s in secs) {
      final e0 = r.errors.length;
      await pickSection(s.name);
      await r.shot('morning_${s.name}_before');
      await answerSection(rid, s, want, limitCheck: s.items.any((i) => i.perChiller && i.kind == 'reading'));
      await r.pumpFor(const Duration(milliseconds: 400));
      await r.shot('morning_${s.name}_done');
      if (r.errors.length > e0) r.note('FlutterErrors in section ${s.name}: ${r.errors.length - e0}');
    }
    final have = await valuesOf(imi, rid);
    final wrong = [for (final e in want.entries) if (!hasAll(have[e.key], e.value)) '${e.key}: ${have[e.key]} (want ${e.value})'];
    expect(wrong, isEmpty, reason: 'answers not as given: $wrong');
    await waitAllSent(timeout: const Duration(seconds: 60));
    await expectNothingRefused('Morning answers');
  });

  await r.run('8 Decision: Slaughter MAY commence recorded', () async {
    await recordMay();
    await waitAllSent(timeout: const Duration(seconds: 45));
    await expectNothingRefused('decision');
    final d = await imi.day(rid);
    expect((d.data['latest_decision'] as Map?)?['verdict'], 'may');
    expect(d.data['decision_stale'], isNot(true));
    await back();
    await r.waitFind(k('part-morning-extra'));
    r.note('day screen after MAY: ${r.textsUnder(k('part-morning-extra'))}');
  });

  await r.run('9 Production: one count', () async {
    await r.tapKey('part-production');
    await r.pumpFor(const Duration(seconds: 1));
    await r.shot('production');
    if (k('prod-placeholder').evaluate().isNotEmpty) {
      r.note('Production: the day\'s form (RM-MORNING v2) has NO production items: the screen shows "Production recording comes in a '
          'later version"; a count cannot be entered through the app (not tested).');
    } else {
      final f = find.byType(TextField);
      expect(f, findsWidgets);
      await r.type(f.first, '12');
    }
    await back();
  }, critical: false);

  await r.run('10 non-conformances Minor, Major, Critical', () async {
    await raiseNc('Minor', 'Slaughter floor', 'Hygiene', 'IT minor: soap dispenser empty at basin 2', shotName: 'nc_minor');
    await raiseNc('Major', 'Chiller', 'Equipment', 'IT major: chiller door seal torn', imm: 'Product moved to chiller 2', shotName: 'nc_major');
    await raiseNc('Critical', 'Evisceration', 'Hygiene', 'IT critical: faecal contamination on carcass',
        imm: 'Line stopped, carcass trimmed', shotName: 'nc_critical');
    await r.waitFind(k('holds'), timeout: const Duration(seconds: 15), what: 'the Critical notice on the day');
    await r.shot('day_after_ncs');
  });

  await r.run("11 Today's CARs after sync", () async {
    await waitAllSent(timeout: const Duration(seconds: 60));
    await expectNothingRefused('NCs');
    await r.tapKey('cars-open');
    final carNo = find.textContaining(RegExp(r'^\d{6}-.+-\d{3}$'));
    await r.waitUntil(() => carNo.evaluate().length >= 3, timeout: const Duration(seconds: 60), what: '3 CAR numbers on Today\'s CARs');
    final nums = carNo.evaluate().map((e) => (e.widget as Text).data).toList();
    r.note('CARs shown: $nums');
    for (final lv in ['Minor', 'Major', 'Critical']) {
      expect(find.text(lv), findsWidgets, reason: '$lv CAR shown');
    }
    await r.shot('cars');
    await back();
  });

  await r.run('12 End of day: summary, sign, submit, waiting then accepted', () async {
    await r.tapKey('part-eod');
    await r.waitFind(k('eod-summary'));
    r.note('EoD summary: ${r.textsUnder(k('eod-summary'))}');
    if (k('eod-blocked').evaluate().isNotEmpty) throw StateError('EoD blocked: ${r.textsUnder(k('eod-blocked'))}');
    await r.shot('eod');
    await signPad();
    await r.shot('eod_signed');
    await r.tapKey('eod-submit');
    await r.waitFind(k('eod-confirm'));
    await r.shot('eod_confirm');
    await r.tapKey('eod-confirm');
    var sawPending = false;
    final end = DateTime.now().add(const Duration(seconds: 90));
    while (k('eod-submitted').evaluate().isEmpty) {
      if (k('eod-pending').evaluate().isNotEmpty && !sawPending) {
        sawPending = true;
        r.note('pending notice: ${r.textsUnder(k('eod-pending'))}');
        await r.shot('eod_waiting_to_send');
      }
      if (DateTime.now().isAfter(end)) throw StateError('the day was not accepted within 90 s');
      await r.t.pump(const Duration(milliseconds: 50));
    }
    if (!sawPending) {
      r.note('"Saved, waiting to send" was not seen on screen (the close was accepted before a frame showed it); '
          'snackbar seen: ${r.snacks.any((s) => s.contains('Saved on this device'))}');
    }
    await r.shot('eod_submitted');
    await expectNothingRefused('close');
    final d = await imi.day(rid);
    expect(d.data['closed'], isNotNull);
    expect((d.data['waiting_to_send'] as List?) ?? const [], isEmpty);
    await back();
    await r.shot('day_closed');
  });

  await r.run('13 sign out with confirm', signOutConfirmed);

  await r.run('14 sign in again, choose PIN', () async {
    await signIn(screenshot: false);
    await choosePin();
    await waitAllSent(timeout: const Duration(seconds: 30));
  });

  await r.run('15 auto-lock: 65 s in the background -> PIN screen', () async {
    final went = DateTime.now();
    var sawAway = false;
    // ignore: avoid_print
    print('IT_MARKER HOME_NOW');
    final end = DateTime.now().add(const Duration(minutes: 4));
    while (true) {
      final st = SchedulerBinding.instance.lifecycleState;
      if (st != AppLifecycleState.resumed) sawAway = true;
      if (sawAway && st == AppLifecycleState.resumed) break;
      if (DateTime.now().isAfter(end)) throw StateError('the app did not go to the background and come back (state $st)');
      await Future<void>.delayed(const Duration(milliseconds: 500));
    }
    final away = DateTime.now().difference(went).inSeconds;
    r.note('back in the foreground after $away s');
    await r.waitFind(k('pin-title'), timeout: const Duration(seconds: 20), what: 'the PIN screen after coming back');
    expect(pinTitle(), 'Enter your PIN');
    await r.shot('pin_after_autolock');
  });

  await r.run('16 wrong PIN twice (tries left shown), then the right PIN', () async {
    await enterPin('9999');
    await r.waitFind(k('pin-msg'));
    final m1 = r.t.widget<Text>(k('pin-msg')).data ?? '';
    await r.shot('pin_wrong_1');
    await enterPin('8888');
    await r.pumpFor(const Duration(milliseconds: 500));
    final m2 = r.t.widget<Text>(k('pin-msg')).data ?? '';
    await r.shot('pin_wrong_2');
    await r.tapKey('pin-key-1');
    final left = find.textContaining('tries left');
    final leftText = left.evaluate().isEmpty ? '(none)' : (r.t.widget<Text>(left.first).data ?? '');
    r.note('wrong PIN messages: "$m1" then "$m2"; while typing: "$leftText"');
    expect(m1, contains('tries left'));
    expect(m2, contains('tries left'));
    expect(m1 == m2, isFalse, reason: 'the count must go down');
    await r.tapKey('pin-del');
    await enterPin(pin);
    await r.waitFind(find.text('Your abattoirs'), timeout: const Duration(seconds: 30), what: 'home after the right PIN');
    await r.shot('home_after_pin');
  });

  await r.run('17 nothing refused, all sent', () async {
    await waitAllSent(timeout: const Duration(seconds: 30));
    await expectNothingRefused('the whole run');
  });
}

Future<void> sizesFlow() async {
  late String rid;
  late Map<String, Map<String, dynamic>> want;
  late List<FormSection> secs;
  final tag = saTag();

  await r.run('S1 sign-in / PIN screens to home', reachHome);
  await r.run('S2 home', () async {
    await waitAllSent(timeout: const Duration(seconds: 30));
    await r.shot('home');
    if (wide) {
      await r.tapKey('sidebar-toggle');
      await r.pumpFor(const Duration(milliseconds: 500));
      await r.shot('home_sidebar_toggled');
      await r.tapKey('sidebar-toggle');
      await r.pumpFor(const Duration(milliseconds: 500));
    } else {
      await openSidebarIfDrawer();
      await r.shot('home_drawer');
      final s = r.t.state<ScaffoldState>(find.byType(Scaffold).first);
      s.closeDrawer();
      await r.pumpFor(const Duration(milliseconds: 500));
    }
  }, critical: false);

  await r.run('S3 day (own shift on PR-CHARLIE)', () async {
    final abs = await imi.abattoirs();
    final ch = abs.firstWhere((a) => a.code == 'PR-CHARLIE');
    final rec = await imi.openShift(ch.id, todaySa(), 'IT $sizeLabel $tag');
    rid = rec.recordId;
    r.note('shift "IT $sizeLabel $tag" record $rid');
    await openDayScreen(rid);
    await waitAllSent(timeout: const Duration(seconds: 45));
    await r.shot('day');
  });

  await r.run('S4 Morning: 2 sections by hand, rest direct, decision', () async {
    await r.tapKey('part-morning');
    await r.waitFind(k('sec-Decision'));
    want = await expectedAnswers(rid);
    secs = await sectionsOf(rid);
    for (final s in secs.take(2)) {
      await pickSection(s.name);
      await r.shot('morning_${s.name}_before');
      await answerSection(rid, s, want, limitCheck: s.items.any((i) => i.perChiller && i.kind == 'reading'));
      await r.shot('morning_${s.name}_done');
    }
    // A section with reading rows and the lots, as shown (answered direct).
    await answerRestDirect(rid, want);
    await waitAllSent(timeout: const Duration(seconds: 60));
    for (final name in ['Sterilizers', 'Ante-mortem']) {
      if (secs.any((s) => s.name == name)) {
        await pickSection(name);
        await r.pumpFor(const Duration(milliseconds: 500));
        await r.shot('morning_$name');
      }
    }
    await recordMay();
    await waitAllSent(timeout: const Duration(seconds: 45));
    await expectNothingRefused('size run Morning');
  });

  await r.run('S5 NC sheet (not saved)', () async {
    await raiseNc('Major', 'Chiller', 'Equipment', 'IT size check, not saved', imm: 'none', save: false, shotName: 'nc_sheet');
    await back();
  }, critical: false);

  await r.run('S6 End of day: sign and submit', () async {
    if (k('part-eod').evaluate().isEmpty) await openDayScreen(rid);
    await r.tapKey('part-eod');
    await r.waitFind(k('eod-summary'));
    if (k('eod-blocked').evaluate().isNotEmpty) throw StateError('EoD blocked: ${r.textsUnder(k('eod-blocked'))}');
    await r.shot('eod');
    await signPad();
    await r.shot('eod_signed');
    await r.tapKey('eod-submit');
    await r.waitFind(k('eod-confirm'));
    await r.shot('eod_confirm');
    await r.tapKey('eod-confirm');
    await r.waitFind(k('eod-submitted'), timeout: const Duration(seconds: 90));
    await r.shot('eod_submitted');
    await expectNothingRefused('size run close');
  });

  await r.run('S7 PIN screen (locked)', () async {
    imiNavigatorKey.currentState!.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const BootScreen()), (_) => false);
    await r.waitFind(k('pin-title'), timeout: const Duration(seconds: 30));
    await r.shot('pin_enter');
    await enterPin('9999');
    await r.waitFind(k('pin-msg'));
    await r.shot('pin_wrong');
    await enterPin(pin);
    await r.waitFind(find.text('Your abattoirs'), timeout: const Duration(seconds: 30));
  });

  await r.run('S8 sign out -> sign-in screen', () async {
    await waitAllSent(timeout: const Duration(seconds: 30));
    await signOutConfirmed();
    await r.shot('signin_after_signout');
  });
}

Future<void> offlineFlow() async {
  late String rid;
  final tag = saTag();
  await r.run('O1 to home', reachHome);
  await r.run('O2 own shift, Morning Facility', () async {
    final abs = await imi.abattoirs();
    final ch = abs.firstWhere((a) => a.code == 'PR-CHARLIE');
    rid = (await imi.openShift(ch.id, todaySa(), 'IT offline $tag')).recordId;
    r.note('offline shift "IT offline $tag" record $rid');
    await openDayScreen(rid);
    await r.tapKey('part-morning');
    await r.waitFind(k('sec-Decision'));
    final secs = await sectionsOf(rid);
    await pickSection(secs.first.name);
    await r.tapKey('yn-pre.facility-yes');
    await waitSaved(rid, 'pre.facility#1', {'answer': 'yes'});
    await back();
    await waitAllSent(timeout: const Duration(seconds: 45));
    await r.tapKey('part-morning');
    await r.waitFind(k('yn-pre.facility-no'));
    await r.shot('offline_before');
  });
  await r.run('O3 wifi off: change an answer, chip shows no signal / waiting', () async {
    // ignore: avoid_print
    print('IT_MARKER OFFLINE_NOW');
    // The Morning screen has no sync chip: watch the services' status, show the day screen's chip after the change.
    await r.waitUntil(() => imi.lastSyncStatus?.online == false, timeout: const Duration(seconds: 90), what: 'the app seeing no signal');
    await r.tapKey('yn-pre.facility-no');
    await waitSaved(rid, 'pre.facility#1', {'answer': 'no'});
    await r.shot('offline_changed_morning');
    await back();
    await r.waitUntil(() => r.chipText().contains('No signal'), timeout: const Duration(seconds: 20), what: 'chip "No signal"');
    r.note('chip while offline: "${r.chipText()}"; pending ${imi.lastSyncStatus?.pending}');
    await r.shot('offline_chip');
    expect(r.chipText(), contains('waiting'));
  });
  await r.run('O4 wifi back: chip returns to All sent, nothing refused', () async {
    final t0 = DateTime.now();
    await waitAllSent(timeout: const Duration(seconds: 180));
    r.note('"All sent" ${DateTime.now().difference(t0).inSeconds} s after the change was seen offline');
    await r.shot('offline_back_all_sent');
    await expectNothingRefused('offline change');
    final d = await imi.day(rid);
    expect((d.data['waiting_to_send'] as List?) ?? const [], isEmpty);
    expect(((d.data['values'] as Map)['pre.facility#1'] as Map)['answer'], 'no');
  });
}
