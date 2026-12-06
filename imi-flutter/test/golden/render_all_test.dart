// Visual responsiveness audit: renders every screen / section / state at phone, phone landscape, tablet, split-screen and large-text
// sizes with the real Poppins and Material Icons fonts, and writes each frame to a PNG (no comparison: this is for looking at).
//
//   flutter test test/golden/render_all_test.dart                      (all sizes)
//   flutter test test/golden/render_all_test.dart --plain-name 1280x800 (one size)
//
// Output folder: IMI_GOLDEN_OUT environment variable, else build/golden_render/. Invented data only (FakeServices).
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart' show FontLoader;
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/dev_fakes.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/screens/pin_screen.dart';
import 'package:imi_inspector/ui/screens/sign_in_screen.dart';
import 'package:imi_inspector/ui/widgets/common.dart' show imiSidebarChoice;
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

// ---------------------------------------------------------------- output

final String outDir = Platform.environment['IMI_GOLDEN_OUT'] ?? '${Directory.current.path}/build/golden_render';

/// Writes every "golden" it is given; never compares.
class WriteOnlyComparator extends GoldenFileComparator {
  @override
  Future<bool> compare(Uint8List imageBytes, Uri golden) async {
    final f = File('$outDir/${golden.path}');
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
  final poppins = FontLoader('Poppins');
  for (final w in ['Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold', 'Black']) {
    final b = File('assets/fonts/Poppins-$w.ttf').readAsBytesSync();
    poppins.addFont(Future.value(ByteData.view(b.buffer)));
  }
  await poppins.load();
  // The Material Icons font from the Flutter SDK cache (the app ships it via uses-material-design).
  final sdk = Platform.environment['FLUTTER_ROOT'] ?? '${Platform.environment['USERPROFILE']}/flutter';
  // Roboto (the app's font since Louis's look, 29 Nov 2026: the phone's own system font) from the same cache.
  final roboto = FontLoader('Roboto');
  for (final w in ['regular', 'medium', 'bold', 'black']) {
    final f = File('$sdk/bin/cache/artifacts/material_fonts/roboto-$w.ttf');
    if (f.existsSync()) roboto.addFont(Future.value(ByteData.view(f.readAsBytesSync().buffer)));
  }
  await roboto.load();
  for (final name in ['MaterialIcons-Regular.otf', 'materialicons-regular.otf']) {
    final f = File('$sdk/bin/cache/artifacts/material_fonts/$name');
    if (f.existsSync()) {
      final b = f.readAsBytesSync();
      await (FontLoader('MaterialIcons')..addFont(Future.value(ByteData.view(b.buffer)))).load();
      break;
    }
  }
}

// ---------------------------------------------------------------- sizes

class Case {
  final String label;
  final Size size;
  final double scale;
  const Case(this.label, this.size, [this.scale = 1.0]);
  String get dir => '${size.width.toInt()}x${size.height.toInt()}${scale != 1.0 ? '_text$scale' : ''}';
  bool get wide => size.width >= 840 && size.height >= 500; // as ImiThemeX.wide
}

const cases = [
  Case('phone small', Size(360, 640)),
  Case('phone', Size(390, 844)),
  Case('phone large', Size(412, 915)),
  Case('phone landscape small', Size(640, 360)),
  Case('phone landscape', Size(844, 390)),
  Case('tablet portrait', Size(800, 1280)),
  Case('tablet landscape (Lenovo)', Size(1280, 800)),
  Case('tablet landscape large', Size(1600, 1000)),
  Case('split screen narrow', Size(640, 800)),
  Case('split screen wide', Size(1000, 800)),
  Case('tablet landscape text 1.3', Size(1280, 800), 1.3),
  Case('phone text 1.3', Size(390, 844), 1.3),
];

// ---------------------------------------------------------------- fake

class GFake extends FakeServices {
  GFake() : super(delay: Duration.zero);
  List<AbattoirRef> abs = FakeServices.abattoirList;
  int? chillers;
  bool stale = false;
  bool forceSync = false;
  SyncStatus? forced;

  @override
  Session? get session {
    final s = super.session;
    if (s == null) return null;
    return Session(personId: s.personId, loginHint: s.loginHint, displayName: 'Thandiwe Mokoena', roles: const ['inspector'], assignments: s.assignments);
  }

  @override
  Future<List<AbattoirRef>> abattoirs() async => abs;

  @override
  Future<DayRecord> day(String recordId) async {
    final d = await super.day(recordId);
    var data = d.data;
    if (chillers != null) data = {...data, 'chillers': chillers};
    if (stale) data = {...data, 'decision_stale': true};
    return DayRecord(recordId: d.recordId, abattoirId: d.abattoirId, date: d.date, data: data);
  }

  @override
  SyncStatus? get lastSyncStatus => forceSync ? forced : super.lastSyncStatus;

  @override
  Stream<SyncStatus> get syncStatus => forceSync ? const Stream<SyncStatus>.empty() : super.syncStatus;
}

class Rig {
  final imi = GFake();
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);
}

const sixAbattoirs = [
  ...FakeServices.abattoirList,
  AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000d', code: 'PR-DELTA', name: 'Delta Meat Processors (invented)', speciesGroup: 'red_meat'),
  AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000e', code: 'PR-ECHO', name: 'Echo Poultry (invented)', speciesGroup: 'poultry'),
  AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000f', code: 'PR-FOXTROT-LONGCODE', name: 'Foxtrot Highveld Regional Abattoir and Cold Storage (invented)', speciesGroup: 'red_meat'),
];

// ---------------------------------------------------------------- answers

const yes = {'answer': 'yes'};
const no = {'answer': 'no'};

Map<String, dynamic> lot(int n, String species) => {
      'lot': 'Lot $n', 'species': species, 'species_other': '', 'insp': '24', 'doa': '0', 'dip': '1', 'em': '0', 'lk': '0', 'fit': '23',
      'permits': 'yes', 'procedures': 'yes', 'defects': '', 'action': 'None needed',
    };

Map<String, dynamic> allOk(int chillers) => {
      'pre.facility#1': yes, 'pre.water_supply#1': yes, 'pre.drains#1': yes, 'pre.floor#1': yes, 'pre.soap#1': yes,
      'pre.stun_eq#1': yes, 'pre.stun_area#1': yes,
      'am.declaration#1': yes, 'am.dead#1': no, 'am.welfare#1': no, 'am.water#1': yes,
      for (var n = 1; n <= chillers; n++) ...{
        'pre.chiller.clean#$n': yes, 'pre.chiller.empty#$n': yes, 'pre.chiller.product#$n': {'answer': 'Fresh'},
        'pre.chiller.temp#$n': {'value': '4.5'},
      },
      for (var s = 1; s <= 5; s++) ...{
        'pre.ster#$s': {'number': 'S$s', 'value': '84'},
        'pre.hw#$s': {'number': 'H$s', 'value': '43'},
      },
      'am.lot#1': lot(1, 'Bovine'),
      'am.notifiable#1': {'status': 'none', 'disease': ''},
    };

/// A mix: one missing answer per section, an over-the-limit reading, a problem answer, a suspected disease, two lots.
Map<String, dynamic> mixed(int chillers) {
  final m = allOk(chillers);
  m.remove('pre.drains#1');
  m['pre.facility#1'] = no;
  m['pre.chiller.temp#2'] = {'value': '9.5'};
  m.remove('pre.chiller.empty#1');
  if (chillers >= 3) m['pre.chiller.product#3'] = {'answer': 'Frozen'};
  if (chillers >= 3) m['pre.chiller.temp#3'] = {'value': '-8'};
  m['pre.ster#3'] = {'number': 'S3', 'value': '78'};
  m.remove('pre.ster#5');
  m['pre.hw#2'] = {'number': 'H2', 'value': ''};
  m.remove('pre.soap#1');
  m['pre.stun_eq#1'] = no;
  m['am.dead#1'] = {'answer': 'yes'};
  m['am.lot#2'] = {...lot(2, 'Sheep'), 'defects': 'Two lame ewes; one C-branded animal, number 114.'};
  m['am.notifiable#1'] = {'status': 'suspected', 'disease': 'Brucellosis'};
  return m;
}

Future<void> put(GFake f, String rid, Map<String, dynamic> m) async {
  for (final e in m.entries) {
    await f.setAnswer(rid, e.key, e.value);
  }
}

// ---------------------------------------------------------------- helpers

final rootKey = GlobalKey();

void setUpCase(WidgetTester t, Case k) {
  t.view.physicalSize = k.size;
  t.view.devicePixelRatio = 1.0;
  t.platformDispatcher.textScaleFactorTestValue = k.scale;
  addTearDown(t.view.reset);
  addTearDown(t.platformDispatcher.clearTextScaleFactorTestValue);
  addTearDown(() => imiSidebarChoice.value = null);
}

Future<void> settle(WidgetTester t, [int n = 10]) async {
  for (var i = 0; i < n; i++) {
    await t.pump(const Duration(milliseconds: 60));
  }
}

Future<void> pumpApp(WidgetTester t, Rig r, Widget home) async {
  // Tear the previous app down fully first (the navigator key is global).
  await t.pumpWidget(const SizedBox());
  await t.pump();
  await t.pumpWidget(RepaintBoundary(key: rootKey, child: ImiApp(key: UniqueKey(), services: r.bundle, home: home)));
  await settle(t);
}

Future<void> precacheAll(WidgetTester t) async {
  final els = find.byType(Image).evaluate().toList();
  if (els.isEmpty) return;
  await t.runAsync(() async {
    for (final e in els) {
      try {
        await precacheImage((e.widget as Image).image, e);
      } catch (_) {}
    }
  });
}

Future<void> shot(WidgetTester t, Case k, String name) async {
  await precacheAll(t);
  await settle(t, 3);
  t.takeException(); // an overflow would still be drawn; the audit wants the picture
  await expectLater(find.byKey(rootKey), matchesGoldenFile('${k.dir}/$name.png'));
}

Future<void> tapKey(WidgetTester t, String key) async {
  final f = find.byKey(Key(key));
  await t.ensureVisible(f.first);
  await t.pump();
  await t.tap(f.first, warnIfMissed: false);
  await settle(t, 6);
}

Future<void> reveal(WidgetTester t, String key) async {
  final f = find.byKey(Key(key));
  if (f.evaluate().isEmpty) return;
  await t.ensureVisible(f.first);
  await settle(t, 3);
}

Future<void> typeInto(WidgetTester t, String fieldKey, String text) async {
  final f = find.descendant(of: find.byKey(Key(fieldKey)), matching: find.byType(EditableText));
  await t.ensureVisible(f.first);
  await t.pump();
  await t.enterText(f.first, text);
  await settle(t, 3);
  FocusManager.instance.primaryFocus?.unfocus();
  await settle(t, 3);
}

void popTop(WidgetTester t) => t.state<NavigatorState>(find.byType(Navigator).first).pop();

Future<(Rig, String)> dayRig({Map<String, dynamic>? answers, int? chillers}) async {
  final r = Rig();
  r.imi.chillers = chillers;
  await r.imi.signIn('thandiwe', 'pw');
  final rid = (await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa())).recordId;
  if (answers != null) await put(r.imi, rid, answers);
  return (r, rid);
}

/// A full Production day at the invented Alpha abattoir (low tier, three lines): MAY recorded, counts, condemnations ("none" on the
/// sheep line), samples with a stun-to-bleed over 60 s and a bleeding time below 8 minutes, two detained carcasses (one decided).
Future<(Rig, String)> prodRig() async {
  final (r, rid) = await dayRig(answers: allOk(2));
  await r.imi.decide(rid, may: true);
  Future<void> s(String k, int slot, Map<String, dynamic> d) => r.imi.setProduction(rid, k, slot, d);
  await s('prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
  await s('prod.count', 102, {'line': 1, 'species': 'Calves', 'head': 3});
  await s('prod.count', 204, {'line': 2, 'species': 'Sheep', 'head': 60});
  await s('prod.carcass_condemnation', 1, {'line': 1, 'species': 'Cattle', 'condition': 'Cysticercosis', 'number': 2});
  await s('prod.carcass_condemnation', 2, {'line': 1, 'species': 'Cattle', 'condition': 'Lymphadenitis (Caseous)', 'number': 1});
  await s('prod.carcass_condemnation', 3, {'line': 2, 'species': 'Sheep', 'none': true});
  await s('prod.offal_condemnation', 1, {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 3});
  await s('prod.offal_condemnation', 2, {'line': 1, 'species': 'Calves', 'item': 'Lungs', 'condition': 'Pneumonia', 'number': 1});
  await s('prod.post_mortem_done', 1, {'line': 1, 'answer': 'yes'});
  await s('prod.stun_to_bleed', 1, {'species': 'Cattle', 'seconds': 45.2, 'source': 'timer'});
  await s('prod.stun_to_bleed', 2, {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'});
  await s('prod.stun_to_bleed', 3, {'species': 'Sheep', 'seconds': 12.5, 'source': 'typed'});
  await s('prod.bleeding', 1, {'species': 'Cattle', 'value': 7, 'unit': 'minutes'});
  await s('prod.bleeding', 2, {'species': 'Sheep', 'value': 6.5, 'unit': 'minutes'});
  await s('prod.bleeding', 3, {'species': 'Goats', 'value': 3, 'unit': 'minutes'});
  await s('prod.detained', 1, {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Lesions in the liver, for the vet'});
  await s('prod.detained', 2, {'carcass_no': '113', 'species': 'Sheep', 'reason': 'Abscess on the shoulder'});
  final msg = ((await r.imi.day(rid)).data['prodMsg'] as Map)['prod.detained#2'];
  await r.imi.send(rid, 'vet.marked', {'detention_message_id': msg, 'vet_id': 'p-1', 'mode': 'inspector_for_vet', 'paper_signed': true, 'outcome': 'passed'});
  return (r, rid);
}

Future<void> openMorningSection(WidgetTester t, Rig r, String rid, String section) async {
  await pumpApp(t, r, DayScreen(recordId: rid));
  await tapKey(t, 'part-morning');
  await tapKey(t, 'sec-$section');
}

const longDesc =
    'Blood and fat residue found on the split saw and on the carcass splitting platform before the start of slaughter. The '
    'cleaning record for the night shift was signed but the equipment was clearly not cleaned. The abattoir supervisor was '
    'called and shown the equipment; he agreed it must be cleaned and sterilised again before any carcass is split.';

// ---------------------------------------------------------------- scenarios

typedef Scenario = Future<void> Function(WidgetTester t, Case k);

final Map<String, Scenario> scenarios = {
  // ---- sign in / PIN
  'signin_empty': (t, k) async {
    await pumpApp(t, Rig(), const SignInScreen());
    await shot(t, k, 'signin_empty');
  },
  'signin_error': (t, k) async {
    await pumpApp(t, Rig(), const SignInScreen());
    await tapKey(t, 'sign-in-go');
    await shot(t, k, 'signin_error_popup');
  },
  'pin_set': (t, k) async {
    final r = Rig();
    await r.imi.signIn('thandiwe', 'pw');
    await pumpApp(t, r, const PinScreen(set: true));
    await tapKey(t, 'pin-key-1');
    await tapKey(t, 'pin-key-2');
    await shot(t, k, 'pin_set');
  },
  'pin_enter_error': (t, k) async {
    final r = Rig();
    await r.imi.signIn('thandiwe', 'pw');
    await r.pin.setPin(pinOwner(r.imi.session), '1234');
    await pumpApp(t, r, const PinScreen(set: false));
    for (final d in '9999'.split('')) {
      await tapKey(t, 'pin-key-$d');
    }
    await tapKey(t, 'pin-ok');
    await shot(t, k, 'pin_enter_error');
  },

  // ---- home
  'home': (t, k) async {
    for (final n in [1, 3, 6]) {
      final r = Rig();
      r.imi.abs = n == 1 ? FakeServices.abattoirList.take(1).toList() : (n == 3 ? FakeServices.abattoirList : sixAbattoirs);
      await r.imi.signIn('thandiwe', 'pw');
      if (n == 3) {
        // States on the cards: in progress, closed, plus an earlier day.
        final a = await r.imi.openDay(FakeServices.abattoirList[0].id, todaySa());
        await put(r.imi, a.recordId, mixed(2));
        final b = await r.imi.openDay(FakeServices.abattoirList[1].id, todaySa());
        await put(r.imi, b.recordId, allOk(2));
        await r.imi.decide(b.recordId, may: true);
        await r.imi.closeDaySigned(b.recordId, signaturePng: 'x');
        await r.imi.openShift(FakeServices.abattoirList[2].id, '2026-11-20', 'Shift 1');
        await r.imi.syncNow();
      }
      for (final mode in k.wide ? const [null, false, true] : const [null]) {
        imiSidebarChoice.value = mode;
        await pumpApp(t, r, const HomeScreen());
        final suffix = mode == null ? '' : (mode ? '_collapsed' : '_expanded');
        await shot(t, k, 'home_${n}ab$suffix');
      }
      imiSidebarChoice.value = null;
    }
  },
  'home_drawer_signout': (t, k) async {
    final r = Rig();
    await r.imi.signIn('thandiwe', 'pw');
    await pumpApp(t, r, const HomeScreen());
    if (!k.wide) {
      await t.tap(find.byTooltip('Open navigation menu'));
      await settle(t);
      await shot(t, k, 'home_drawer');
    }
    await t.tap(find.byKey(const Key('sign-out')));
    await settle(t);
    await shot(t, k, 'signout_confirm');
  },
  'sync_chip': (t, k) async {
    final states = <String, SyncStatus?>{
      'connecting': null,
      'all_sent': SyncStatus(pending: 0, refused: 0, online: true, lastSync: DateTime(2026, 11, 26, 8, 30)),
      'waiting': const SyncStatus(pending: 7, refused: 0, online: true),
      'no_signal': const SyncStatus(pending: 12, refused: 0, online: false),
      'refused': const SyncStatus(pending: 2, refused: 3, online: true),
    };
    for (final e in states.entries) {
      final r = Rig();
      await r.imi.signIn('thandiwe', 'pw');
      final rid = (await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa())).recordId;
      r.imi
        ..forceSync = true
        ..forced = e.value;
      await pumpApp(t, r, DayScreen(recordId: rid));
      await shot(t, k, 'sync_${e.key}');
    }
  },

  // ---- day
  'day_states': (t, k) async {
    var (r, rid) = await dayRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await shot(t, k, 'day_not_started');

    (r, rid) = await dayRig(answers: mixed(2));
    await r.imi.raiseNonConformance(rid, level: 'Critical', description: 'Split saw not cleaned', extra: {'immediate_action': 'Stopped'});
    await r.imi.decide(rid, may: false, reasons: 'Facility not clean; sterilizer 3 below 82 °C');
    await pumpApp(t, r, DayScreen(recordId: rid));
    await shot(t, k, 'day_in_progress_may_not');

    (r, rid) = await dayRig(answers: allOk(2));
    await r.imi.decide(rid, may: true);
    await r.imi.closeDaySigned(rid, signaturePng: 'x');
    await r.imi.syncNow();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await shot(t, k, 'day_closed');
  },

  // ---- morning sections
  'morning_sections': (t, k) async {
    for (final s in ['Facility', 'Chillers', 'Slaughter floor', 'Sterilizers', 'Hand-wash basins', 'Stunning', 'Ante-mortem']) {
      final (r, rid) = await dayRig(answers: mixed(2));
      await openMorningSection(t, r, rid, s);
      final name = 'morning_${s.toLowerCase().replaceAll(RegExp(r'[^a-z]+'), '_')}';
      await shot(t, k, name);
      if (s == 'Sterilizers' || s == 'Ante-mortem' || s == 'Chillers') {
        await reveal(t, 'sec-next');
        await shot(t, k, '${name}_end');
      }
    }
  },
  'morning_chillers4': (t, k) async {
    final (r, rid) = await dayRig(answers: mixed(4), chillers: 4);
    await openMorningSection(t, r, rid, 'Chillers');
    await shot(t, k, 'morning_chillers_4');
    await reveal(t, 'chiller-3');
    await shot(t, k, 'morning_chillers_4_mid');
  },
  'morning_facility_empty': (t, k) async {
    final (r, rid) = await dayRig();
    await openMorningSection(t, r, rid, 'Facility');
    await shot(t, k, 'morning_facility_empty');
  },

  // ---- decision
  'decision': (t, k) async {
    var (r, rid) = await dayRig(answers: mixed(2));
    await openMorningSection(t, r, rid, 'Decision');
    await shot(t, k, 'decision_none');
    await reveal(t, 'dec-not');
    await shot(t, k, 'decision_none_buttons');

    await tapKey(t, 'dec-not');
    await typeInto(t, 'dec-reasons', 'Facility not clean; sterilizer 3 below 82 °C; one chiller over 7 °C.');
    await reveal(t, 'dec-record');
    await shot(t, k, 'decision_may_not_reasons');

    (r, rid) = await dayRig(answers: allOk(2));
    await openMorningSection(t, r, rid, 'Decision');
    await tapKey(t, 'dec-may');
    await shot(t, k, 'decision_may');

    (r, rid) = await dayRig(answers: allOk(2));
    await r.imi.decide(rid, may: true);
    r.imi.stale = true;
    await openMorningSection(t, r, rid, 'Decision');
    await shot(t, k, 'decision_out_of_date');
  },

  // ---- production
  'production': (t, k) async {
    var (r, rid) = await dayRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-production');
    await shot(t, k, 'production_no_decision');

    (r, rid) = await dayRig(answers: mixed(2));
    await r.imi.decide(rid, may: false, reasons: 'Facility not clean');
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-production');
    await shot(t, k, 'production_locked');
  },
  'production_counts': (t, k) async {
    final (r, rid) = await prodRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await shot(t, k, 'production_day_in_progress');
    await tapKey(t, 'part-production');
    await shot(t, k, 'production_counts');
    for (final key in ['carcass', 'offal', 'pm-done']) {
      await reveal(t, key);
      await shot(t, k, 'production_counts_$key');
    }
    await tapKey(t, 'carc-cond-all');
    await shot(t, k, 'production_counts_conditions_all');
    await tapKey(t, 'prod-done');
    await reveal(t, 'issues');
    await shot(t, k, 'production_open_items');
  },
  'production_tiers': (t, k) async {
    for (final ab in [1, 2]) {
      final r = Rig();
      await r.imi.signIn('thandiwe', 'pw');
      final rid = (await r.imi.openDay(FakeServices.abattoirList[ab].id, todaySa())).recordId;
      await r.imi.decide(rid, may: true);
      await r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 30});
      await r.imi.setProduction(rid, 'prod.scheduled_check', 101,
          {'line': 1, 'check': ab == 1 ? 'ster1' : 'ster', 'ok': 'yes', 'value': 84});
      await pumpApp(t, r, DayScreen(recordId: rid));
      await tapKey(t, 'part-production');
      await reveal(t, 'checks');
      await shot(t, k, ab == 1 ? 'production_checks_medium' : 'production_checks_high');
    }
  },
  'production_stun_bleed': (t, k) async {
    final (r, rid) = await prodRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-production');
    await tapKey(t, 'psec-sb');
    await shot(t, k, 'production_stun_bleed');
    await reveal(t, 'sb-list');
    await shot(t, k, 'production_stun_samples');
    await reveal(t, 'bleed-list');
    await shot(t, k, 'production_bleeding_samples');
    await tapKey(t, 'sb-nc-2');
    await settle(t);
    await shot(t, k, 'production_stun_nc_prefilled');
  },
  'production_detained': (t, k) async {
    final (r, rid) = await prodRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-production');
    await tapKey(t, 'psec-det');
    await shot(t, k, 'production_detained');
    await tapKey(t, 'detdec-1-partially_condemned');
    await tapKey(t, 'detvet-1-p-1');
    await reveal(t, 'det-record-1');
    await shot(t, k, 'production_detained_vet_form');
    await tapKey(t, 'pnotif-suspected');
    await tapKey(t, 'pdisease-Brucellosis');
    await reveal(t, 'notif-card-prod');
    await shot(t, k, 'production_notifiable_raised');
  },
  'production_done_and_eod': (t, k) async {
    final (r, rid) = await prodRig();
    await r.imi.setProduction(rid, 'prod.post_mortem_done', 2, {'line': 2, 'answer': 'yes'});
    await r.imi.setProduction(rid, 'prod.complete', 1, {'done': true});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await shot(t, k, 'production_day_done');
    await tapKey(t, 'part-eod');
    await reveal(t, 'eod-prod');
    await shot(t, k, 'eod_production_totals');
    await reveal(t, 'eod-det');
    await shot(t, k, 'eod_production_totals_end');
  },

  // ---- raise NC
  'nc_sheet': (t, k) async {
    for (final level in ['none', 'Minor', 'Major', 'Critical']) {
      final (r, rid) = await dayRig();
      await pumpApp(t, r, DayScreen(recordId: rid));
      await tapKey(t, 'raise-nc');
      await settle(t);
      if (level != 'none') {
        await tapKey(t, 'sev-$level');
        await tapKey(t, 'area-Slaughter floor');
        await tapKey(t, 'cat-Hygiene');
        await typeInto(t, 'nc-desc', longDesc);
        if (level == 'Critical') await tapKey(t, 'rtype-fsa_staff');
      }
      final f = find.text('Raise non-conformance');
      if (f.evaluate().isNotEmpty) await t.ensureVisible(f.last);
      await settle(t, 3);
      await shot(t, k, 'nc_${level.toLowerCase()}');
      if (level == 'Critical') {
        await reveal(t, 'nc-save');
        await shot(t, k, 'nc_critical_end');
      }
    }
  },
  'nc_keyboard': (t, k) async {
    final (r, rid) = await dayRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'raise-nc');
    await settle(t);
    await tapKey(t, 'sev-Major');
    final f = find.descendant(of: find.byKey(const Key('nc-desc')), matching: find.byType(EditableText));
    await t.ensureVisible(f);
    await t.tap(f, warnIfMissed: false);
    // A soft keyboard of about 40 % of the height (phone portrait) / 55 % (landscape).
    final h = k.size.height * (k.size.width > k.size.height ? 0.55 : 0.4);
    t.view.viewInsets = FakeViewPadding(bottom: h);
    addTearDown(t.view.resetViewInsets);
    await settle(t);
    await t.enterText(f, longDesc);
    await settle(t);
    await shot(t, k, 'nc_keyboard');
  },
  'decision_keyboard': (t, k) async {
    final (r, rid) = await dayRig(answers: mixed(2));
    await openMorningSection(t, r, rid, 'Decision');
    await tapKey(t, 'dec-not');
    final f = find.descendant(of: find.byKey(const Key('dec-reasons')), matching: find.byType(EditableText));
    await t.ensureVisible(f);
    await t.tap(f, warnIfMissed: false);
    final h = k.size.height * (k.size.width > k.size.height ? 0.55 : 0.4);
    t.view.viewInsets = FakeViewPadding(bottom: h);
    addTearDown(t.view.resetViewInsets);
    await settle(t);
    await t.enterText(f, 'Facility not clean');
    await settle(t);
    await shot(t, k, 'decision_keyboard');
  },

  // ---- CARs
  'cars': (t, k) async {
    var (r, rid) = await dayRig();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'cars-open');
    await shot(t, k, 'cars_0');

    (r, rid) = await dayRig();
    await r.imi.raiseNonConformance(rid, level: 'Critical', description: longDesc, extra: {'area': 'Slaughter floor', 'immediate_action': 'Stopped'});
    await r.imi.raiseNonConformance(rid, level: 'Major', description: 'Hand-wash basin 2 cold water only', extra: {'area': 'Slaughter floor'});
    await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Pen gate latch broken', extra: {'area': 'Lairage'});
    await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Records of the night clean not filled in', extra: {'area': 'Other'});
    await r.imi.raiseNonConformance(rid, level: 'Major', description: 'Chiller 2 door seal torn', extra: {'area': 'Chiller'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'cars-open');
    await shot(t, k, 'cars_several');
  },

  // ---- end of day
  'eod': (t, k) async {
    var (r, rid) = await dayRig(answers: mixed(2));
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    await shot(t, k, 'eod_blocked');

    (r, rid) = await dayRig(answers: allOk(2));
    await r.imi.decide(rid, may: true);
    await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Pen gate latch broken', extra: {'area': 'Lairage'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    await shot(t, k, 'eod_signature');
    await reveal(t, 'eod-submit');
    await shot(t, k, 'eod_signature_end');

    (r, rid) = await dayRig(answers: allOk(2));
    await r.imi.decide(rid, may: true);
    await r.imi.closeDaySigned(rid, signaturePng: 'x', otherIssues: 'Water pressure low between 07:00 and 07:30.');
    r.imi.forceSync = true; // keep the close in the outbox: no sync
    r.imi.forced = const SyncStatus(pending: 1, refused: 0, online: false);
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    await shot(t, k, 'eod_waiting_to_send');

    (r, rid) = await dayRig(answers: allOk(2));
    await r.imi.decide(rid, may: true);
    await r.imi.closeDaySigned(rid, signaturePng: 'x');
    await r.imi.syncNow();
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    await shot(t, k, 'eod_closed');
  },
};

void main() {
  setUpAll(() async {
    goldenFileComparator = WriteOnlyComparator();
    await loadFonts();
  });

  for (final k in cases) {
    group(k.dir, () {
      for (final e in scenarios.entries) {
        testWidgets('${e.key} ${k.dir}', (t) async {
          setUpCase(t, k);
          await e.value(t, k);
        });
      }
    });
  }
}
