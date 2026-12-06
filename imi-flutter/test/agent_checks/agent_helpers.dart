// Shared helpers for the agent's checks. INVENTED DATA ONLY.
//
// RealishFake = FakeServices plus what the REAL services (ImiServicesImpl._record) add to every day: the derived decision keys
// (latest_decision, needs_resolution, prod_locked, decision_stale, holds, waiting) from sync/view.dart deriveMorning, and a cars()
// that can answer "FSA has not got them yet" (the real cars() lists only the server's CARs: no signal = empty).
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart' show FontLoader;
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl, formForDay, morningFingerprint;
import 'package:imi_inspector/sync/view.dart' show deriveMorning;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/dev_fakes.dart';
import 'package:imi_inspector/ui/widgets/common.dart' show imiSidebarChoice;
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

class RealishFake extends FakeServices {
  RealishFake() : super(delay: Duration.zero);

  /// false = as the real services with no signal yet: cars() is empty (FSA has not received the non-conformances).
  bool serverHasCars = true;

  /// Extra FSA staff (e.g. one person at two abattoirs).
  List<Map<String, dynamic>> extraStaff = const [];

  @override
  Future<DayRecord> day(String recordId) async {
    final d = await super.day(recordId);
    final data = d.data;
    final f = formForDay(forms, data);
    final fh = f == null ? null : morningFingerprint(f, data['chillers'], (data['values'] as Map?) ?? const {});
    final v = deriveMorning(data, fh);
    return DayRecord(recordId: d.recordId, abattoirId: d.abattoirId, date: d.date, data: {
      ...data,
      'decisions': v['decisions'],
      'latest_decision': v['latest'],
      'needs_resolution': v['needsRes'],
      'prod_locked': v['prodLocked'],
      'decision_stale': v['stale'],
      'holds': v['holds'],
      'waiting': v['waiting'],
    });
  }

  @override
  Future<List<Map<String, dynamic>>> cars(String recordId) async => serverHasCars ? super.cars(recordId) : const [];

  @override
  Future<List<Map<String, dynamic>>> fsaStaff() async => [...await super.fsaStaff(), ...extraStaff];
}

class ARig {
  final imi = RealishFake();
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);
}

class Size2 {
  final String label;
  final Size size;
  final double scale;
  final bool dark;
  const Size2(this.label, this.size, {this.scale = 1.0, this.dark = false});
  @override
  String toString() => label;
}

const sizes = [
  Size2('360x640', Size(360, 640)),
  Size2('360x640 text1.3', Size(360, 640), scale: 1.3),
  Size2('390x844', Size(390, 844)),
  Size2('390x844 dark', Size(390, 844), dark: true),
  Size2('1280x800', Size(1280, 800)),
  Size2('1280x800 text1.3', Size(1280, 800), scale: 1.3),
  Size2('1280x800 dark', Size(1280, 800), dark: true),
];

void setSize(WidgetTester t, Size2 k) {
  t.view.physicalSize = k.size;
  t.view.devicePixelRatio = 1.0;
  t.platformDispatcher.textScaleFactorTestValue = k.scale;
  t.platformDispatcher.platformBrightnessTestValue = k.dark ? Brightness.dark : Brightness.light;
  addTearDown(t.view.reset);
  addTearDown(t.platformDispatcher.clearTextScaleFactorTestValue);
  addTearDown(t.platformDispatcher.clearPlatformBrightnessTestValue);
  addTearDown(() => imiSidebarChoice.value = null);
}

Future<void> settle(WidgetTester t, [int n = 10]) async {
  for (var i = 0; i < n; i++) {
    await t.pump(const Duration(milliseconds: 60));
  }
}

/// Every exception so far (an overflow is reported once per frame; all are collected).
List<Object> allExceptions(WidgetTester t) {
  final out = <Object>[];
  for (var e = t.takeException(); e != null; e = t.takeException()) {
    out.add(e);
  }
  return out;
}

void clean(WidgetTester t, String where) {
  final e = allExceptions(t);
  expect(e, isEmpty, reason: '$where: $e');
}

Future<void> tapKey(WidgetTester t, String key) async {
  final f = find.byKey(Key(key));
  expect(f, findsWidgets, reason: 'no widget with key $key');
  // A BigButton / MidButton key sits on a wrapper that may be wider than the button: tap the button inside it.
  final inner = find.descendant(of: f.first, matching: find.byWidgetPredicate((w) => w is ButtonStyleButton || w is InkWell));
  final target = inner.evaluate().isNotEmpty ? inner.first : f.first;
  await t.ensureVisible(target);
  await t.pump();
  await t.tap(target);
  await settle(t, 6);
}

Future<void> tapText(WidgetTester t, String text) async {
  final f = find.text(text);
  expect(f, findsWidgets, reason: 'no text "$text"');
  await t.ensureVisible(f.first);
  await t.pump();
  await t.tap(f.first);
  await settle(t, 6);
}

Finder field(String key) => find.descendant(of: find.byKey(Key(key)), matching: find.byType(EditableText));

/// Types into the field and leaves it (the app saves a box when it is left), as an inspector tapping elsewhere.
Future<void> typeAndLeave(WidgetTester t, String key, String text) async {
  final f = field(key);
  await t.ensureVisible(f.first);
  await t.pump();
  await t.tap(f.first);
  await t.pump();
  await t.enterText(f.first, text);
  await settle(t, 2);
  FocusManager.instance.primaryFocus?.unfocus();
  await settle(t, 6);
}

/// Types into the field and keeps the focus there.
Future<void> typeOnly(WidgetTester t, String key, String text) async {
  final f = field(key);
  await t.ensureVisible(f.first);
  await t.pump();
  await t.tap(f.first);
  await t.pump();
  await t.enterText(f.first, text);
  await settle(t, 3);
}

void popTop(WidgetTester t) => t.state<NavigatorState>(find.byType(Navigator).first).pop();

Future<String> openToday(ARig r) async {
  await r.imi.signIn('inspector', 'pw');
  final d = await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa());
  return d.recordId;
}

Future<void> pumpApp(WidgetTester t, ARig r, Widget home) async {
  await t.pumpWidget(ImiApp(services: r.bundle, home: home));
  await settle(t);
}

bool enabled(WidgetTester t, Finder button) {
  final w = t.widget(find.descendant(of: button, matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).first);
  return (w as ButtonStyleButton).onPressed != null;
}

// ---------------------------------------------------------------- answers

const yes = {'answer': 'yes'};
const no = {'answer': 'no'};

/// Everything in order, except what the tester had: the hand-wash readings and the lot are left out (filled by the test).
Map<String, dynamic> morningExceptHwAndLot(int chillers) => {
      'pre.facility#1': yes, 'pre.water_supply#1': yes, 'pre.drains#1': yes, 'pre.floor#1': yes, 'pre.soap#1': yes,
      'pre.stun_eq#1': yes, 'pre.stun_area#1': yes,
      'am.declaration#1': yes, 'am.dead#1': no, 'am.welfare#1': no, 'am.water#1': yes,
      for (var n = 1; n <= chillers; n++) ...{
        'pre.chiller.clean#$n': yes, 'pre.chiller.empty#$n': yes, 'pre.chiller.product#$n': {'answer': 'Fresh'},
        'pre.chiller.temp#$n': {'value': '4.5'},
      },
      for (var s = 1; s <= 5; s++) 'pre.ster#$s': {'number': 'S$s', 'value': '84'},
      'am.notifiable#1': {'status': 'none', 'disease': ''},
    };

/// A lot with a problem (2 dead on arrival) and no action taken yet.
Map<String, dynamic> problemLot({String action = ''}) => {
      'lot': 'Lot 1', 'species': 'Bovine', 'species_other': '', 'insp': '30', 'doa': '2', 'dip': '0', 'em': '0', 'lk': '0', 'fit': '28',
      'permits': 'yes', 'procedures': 'yes', 'defects': '', 'action': action,
    };

Future<void> put(FakeServices f, String rid, Map<String, dynamic> m) async {
  for (final e in m.entries) {
    await f.setAnswer(rid, e.key, e.value);
  }
}

// ---------------------------------------------------------------- PNGs to look at

final String shotDir = Platform.environment['IMI_GOLDEN_OUT'] ?? '${Directory.current.path}/build/agent_shots';

class WriteOnlyComparator extends GoldenFileComparator {
  @override
  Future<bool> compare(Uint8List imageBytes, Uri golden) async {
    final f = File('$shotDir/${golden.path}');
    f.parent.createSync(recursive: true);
    f.writeAsBytesSync(imageBytes);
    return true;
  }

  @override
  Future<void> update(Uri golden, Uint8List imageBytes) => compare(imageBytes, golden);

  @override
  Uri getTestUri(Uri key, int? version) => key;
}

Future<void> loadFonts() async {
  final sdk = Platform.environment['FLUTTER_ROOT'] ?? '${Platform.environment['USERPROFILE']}/flutter';
  final roboto = FontLoader('Roboto');
  for (final w in ['regular', 'medium', 'bold', 'black']) {
    final f = File('$sdk/bin/cache/artifacts/material_fonts/roboto-$w.ttf');
    if (f.existsSync()) roboto.addFont(Future.value(ByteData.view(f.readAsBytesSync().buffer)));
  }
  await roboto.load();
  final poppins = FontLoader('Poppins');
  for (final w in ['Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold', 'Black']) {
    final f = File('assets/fonts/Poppins-$w.ttf');
    if (f.existsSync()) poppins.addFont(Future.value(ByteData.view(f.readAsBytesSync().buffer)));
  }
  await poppins.load();
  for (final name in ['MaterialIcons-Regular.otf', 'materialicons-regular.otf']) {
    final f = File('$sdk/bin/cache/artifacts/material_fonts/$name');
    if (f.existsSync()) {
      await (FontLoader('MaterialIcons')..addFont(Future.value(ByteData.view(f.readAsBytesSync().buffer)))).load();
      break;
    }
  }
}
