// Responsive layout: every main screen at phone, tablet portrait, tablet landscape and large text sizes, with the sidebar expanded
// and collapsed (and while it animates), must lay out with no overflow or exception. Invented data (FakeServices).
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

/// FakeServices with a long name, several roles, and names that can change (as after a sync refresh).
class LongNameFake extends FakeServices {
  LongNameFake() : super(delay: Duration.zero);
  String name = 'Fiona Assistant Regional Manager';
  List<AbattoirRef> abs = FakeServices.abattoirList;

  @override
  Session? get session {
    final s = super.session;
    if (s == null) return null;
    return Session(
        personId: s.personId, loginHint: s.loginHint, displayName: name, roles: const ['inspector', 'arm', 'ho'], assignments: s.assignments);
  }

  @override
  Future<List<AbattoirRef>> abattoirs() async => abs;
}

class Rig {
  final imi = LongNameFake();
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);
}

class Case {
  final Size size;
  final double scale;
  const Case(this.size, [this.scale = 1.0]);
  @override
  String toString() => '${size.width.toInt()}x${size.height.toInt()}${scale != 1.0 ? ' text x$scale' : ''}';
}

const cases = [
  Case(Size(360, 640)),
  Case(Size(412, 915)),
  Case(Size(800, 1280)),
  Case(Size(1280, 800)),
  Case(Size(1600, 1000)),
  Case(Size(1280, 800), 1.3),
  Case(Size(360, 640), 1.3),
  Case(Size(1000, 640)), // tablet split screen / short landscape: permanent sidebar, rail by default
  Case(Size(640, 360)), // phone landscape
];

void setUp_(WidgetTester t, Case k) {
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

void clean(WidgetTester t, String where) {
  final e = t.takeException();
  expect(e, isNull, reason: '$where: $e');
}

Future<void> tapKey(WidgetTester t, String key) async {
  final f = find.byKey(Key(key));
  await t.ensureVisible(f);
  await t.pump();
  await t.tap(f, warnIfMissed: false);
  await settle(t, 6);
}

void popTop(WidgetTester t) => t.state<NavigatorState>(find.byType(Navigator).first).pop();

/// A full Production day on the invented Alpha abattoir (low tier, three lines): counts, condemnations, samples with flags, detained.
Future<void> fillProduction(FakeServices f, String rid) async {
  Future<void> s(String k, int slot, Map<String, dynamic> d) => f.setProduction(rid, k, slot, d);
  await s('prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
  await s('prod.count', 102, {'line': 1, 'species': 'Calves', 'head': 3});
  await s('prod.count', 204, {'line': 2, 'species': 'Sheep', 'head': 60});
  await s('prod.carcass_condemnation', 1, {'line': 1, 'species': 'Cattle', 'condition': 'Cysticercosis', 'number': 2});
  await s('prod.carcass_condemnation', 2, {'line': 1, 'species': 'Cattle', 'condition': 'Lymphadenitis (Caseous)', 'number': 1});
  await s('prod.carcass_condemnation', 3, {'line': 2, 'species': 'Sheep', 'none': true});
  await s('prod.offal_condemnation', 1, {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 3});
  await s('prod.post_mortem_done', 1, {'line': 1, 'answer': 'yes'});
  await s('prod.stun_to_bleed', 1, {'species': 'Cattle', 'seconds': 45.2, 'source': 'timer'});
  await s('prod.stun_to_bleed', 2, {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'});
  await s('prod.bleeding', 1, {'species': 'Cattle', 'value': 7, 'unit': 'minutes'});
  await s('prod.bleeding', 2, {'species': 'Goats', 'value': 3, 'unit': 'minutes'});
  await s('prod.detained', 1, {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Lesions in the liver, for the vet'});
  await s('prod.detained', 2, {'carcass_no': '113', 'species': 'Sheep', 'reason': 'Abscess on the shoulder'});
  final msg = ((await f.day(rid)).data['prodMsg'] as Map)['prod.detained#2'];
  await f.send(rid, 'vet.marked', {'detention_message_id': msg, 'vet_id': 'p-1', 'mode': 'inspector_for_vet', 'paper_signed': true, 'outcome': 'passed'});
}

void main() {
  for (final k in cases) {
    testWidgets('production: counts, stun and bleed, detained, open items, notifiable at $k', (t) async {
      setUp_(t, k);
      final r = Rig();
      await r.imi.signIn('fiona', 'pw');
      final rid = (await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa())).recordId;
      await r.imi.decide(rid, may: true);
      await fillProduction(r.imi, rid);
      await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
      await settle(t);
      clean(t, 'day');
      await tapKey(t, 'part-production');
      clean(t, 'counts');
      await tapKey(t, 'carc-cond-all');
      clean(t, 'condition list open');
      await tapKey(t, 'line-2');
      clean(t, 'line 2');
      await tapKey(t, 'psec-sb');
      clean(t, 'stun and bleed');
      await tapKey(t, 'sb-nc-2');
      clean(t, 'nc pre-filled');
      popTop(t);
      await settle(t);
      await tapKey(t, 'psec-det');
      clean(t, 'detained');
      await tapKey(t, 'detdec-1-partially_condemned');
      clean(t, 'vet form');
      await tapKey(t, 'pnotif-suspected');
      clean(t, 'notifiable');
      await tapKey(t, 'prod-done');
      clean(t, 'open items');
      popTop(t);
      await settle(t);
      await tapKey(t, 'part-eod');
      clean(t, 'end of day with production');
    });

    testWidgets('production medium and high tier checks at $k', (t) async {
      setUp_(t, k);
      for (final ab in [1, 2]) {
        final r = Rig();
        await r.imi.signIn('fiona', 'pw');
        final rid = (await r.imi.openDay(FakeServices.abattoirList[ab].id, todaySa())).recordId;
        await r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 30});
        await t.pumpWidget(const SizedBox());
        await t.pump();
        await t.pumpWidget(ImiApp(key: UniqueKey(), services: r.bundle, home: DayScreen(recordId: rid)));
        await settle(t);
        await tapKey(t, 'part-production');
        clean(t, 'checks tier $ab');
        await t.ensureVisible(find.byKey(const Key('checks')));
        await settle(t, 2);
        clean(t, 'checks tier $ab visible');
      }
    });

    testWidgets('production locked (may NOT) at $k', (t) async {
      setUp_(t, k);
      final r = Rig();
      await r.imi.signIn('fiona', 'pw');
      final rid = (await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa())).recordId;
      await r.imi.setProduction(rid, 'prod.detained', 1, {'carcass_no': '7', 'species': 'Cattle', 'reason': 'Abscess'});
      await r.imi.decide(rid, may: false, reasons: 'Facility not clean; sterilizer 3 below 82 °C');
      await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
      await settle(t);
      await tapKey(t, 'part-production');
      clean(t, 'locked');
      expect(find.byKey(const Key('prod-instruction')), findsOneWidget);
      await tapKey(t, 'psec-det');
      clean(t, 'locked detained');
    });

    for (final mode in const [null, false, true]) {
      final label = mode == null ? 'auto' : (mode ? 'collapsed' : 'expanded');
      testWidgets('home + sidebar ($label) at $k', (t) async {
        setUp_(t, k);
        imiSidebarChoice.value = mode;
        final r = Rig();
        await r.imi.signIn('fiona', 'pw');
        await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
        await settle(t);
        clean(t, 'home');
        expect(find.byKey(const Key('ab-PR-ALPHA')), findsOneWidget);
        if (k.size.width < 840) {
          await t.tap(find.byTooltip('Open navigation menu'));
          await settle(t);
          clean(t, 'drawer');
          expect(find.byKey(const Key('sidebar-name')), findsOneWidget);
        }
        // Sign out is always on screen (never scrolled away), whatever the height.
        final out = find.byKey(const Key('sign-out'));
        expect(out, findsOneWidget);
        final r0 = t.getRect(out);
        expect(r0.bottom, lessThanOrEqualTo(k.size.height + 0.01));
        expect(r0.top, greaterThanOrEqualTo(0));
      });
    }

    testWidgets('sidebar collapse / expand animation at $k', (t) async {
      setUp_(t, k);
      if (k.size.width < 840) return; // a drawer there, no permanent sidebar
      final r = Rig();
      await r.imi.signIn('fiona', 'pw');
      await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
      await settle(t);
      for (var round = 0; round < 2; round++) {
        await t.tap(find.byKey(const Key('sidebar-toggle')));
        for (var i = 0; i < 16; i++) {
          await t.pump(const Duration(milliseconds: 16));
          clean(t, 'toggle $round frame $i');
        }
        await settle(t, 3);
        clean(t, 'toggle $round end');
      }
      // The rail at 76 shows its icons with tooltips.
      imiSidebarChoice.value = true;
      await settle(t, 5);
      expect(find.byTooltip('Sign out'), findsOneWidget);
      expect(find.byTooltip('Today: your abattoirs'), findsOneWidget);
      clean(t, 'rail');
    });

    testWidgets('sign in and PIN at $k', (t) async {
      setUp_(t, k);
      final r = Rig();
      await t.pumpWidget(ImiApp(services: r.bundle, home: const SignInScreen(message: 'Too many wrong PINs. Sign in again.')));
      await settle(t);
      clean(t, 'sign in');
      expect(find.byKey(const Key('sign-in-alert')), findsOneWidget); // the reason shows as the Veritas-style popup
      await tapKey(t, 'sign-in-alert-ok');
      await r.imi.signIn('fiona', 'pw');
      await t.pumpWidget(ImiApp(services: r.bundle, home: const PinScreen(set: true)));
      await settle(t);
      clean(t, 'pin');
      for (final d in '12'.split('')) {
        await tapKey(t, 'pin-key-$d');
      }
      await tapKey(t, 'pin-ok'); // too short: shows the message
      clean(t, 'pin message');
      expect(find.byKey(const Key('pin-msg')), findsOneWidget);
    });

    testWidgets('day, morning (every section), production, end of day, CARs, raise NC at $k', (t) async {
      setUp_(t, k);
      final r = Rig();
      await r.imi.signIn('fiona', 'pw');
      final rid = (await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa())).recordId;
      await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
      await settle(t);
      clean(t, 'day');

      await tapKey(t, 'part-morning');
      clean(t, 'morning');
      for (var i = 0; i < 12 && find.byKey(const Key('sec-next')).evaluate().isNotEmpty; i++) {
        await tapKey(t, 'sec-next');
        clean(t, 'morning section $i');
      }
      expect(find.byKey(const Key('dec-record')), findsOneWidget);
      await tapKey(t, 'dec-not');
      clean(t, 'decision');
      await tapKey(t, 'raise-nc');
      clean(t, 'nc sheet');
      await tapKey(t, 'sev-Critical');
      await tapKey(t, 'rtype-fsa_staff');
      clean(t, 'nc sheet filled');
      popTop(t);
      await settle(t);
      popTop(t);
      await settle(t);

      for (final part in const ['production', 'eod']) {
        await tapKey(t, 'part-$part');
        clean(t, part);
        popTop(t);
        await settle(t);
      }
      await tapKey(t, 'cars-open');
      clean(t, 'cars');
    });
  }

  testWidgets('a name or abattoir renamed by a sync shows without signing in again', (t) async {
    setUp_(t, const Case(Size(1280, 800)));
    final r = Rig();
    await r.imi.signIn('fiona', 'pw');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(find.text('Welcome, Fiona Assistant Regional Manager'), findsOneWidget);
    r.imi.name = 'Fiona Mokoena';
    final a = FakeServices.abattoirList.first;
    r.imi.abs = [
      AbattoirRef(id: a.id, code: a.code, name: 'Renamed Abattoir', speciesGroup: a.speciesGroup),
      ...FakeServices.abattoirList.skip(1),
    ];
    await r.imi.syncNow();
    await settle(t);
    expect(find.text('Welcome, Fiona Mokoena'), findsOneWidget);
    expect(find.text('Fiona Mokoena'), findsOneWidget); // the sidebar header
    expect(find.text('Renamed Abattoir'), findsOneWidget);
    clean(t, 'refresh');
  });

  testWidgets('home cards reflow 1 / 2 / 3 columns by the room', (t) async {
    Future<int> cols(Size s) async {
      t.view.physicalSize = s;
      t.view.devicePixelRatio = 1.0;
      final r = Rig();
      await r.imi.signIn('fiona', 'pw');
      await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
      await settle(t);
      final tops = {
        for (final a in FakeServices.abattoirList.take(3)) t.getTopLeft(find.byKey(Key('ab-${a.code}'))).dy,
      };
      return 4 - tops.length;
    }

    addTearDown(t.view.reset);
    addTearDown(() => imiSidebarChoice.value = null);
    expect(await cols(const Size(412, 915)), 1);
    expect(await cols(const Size(800, 1280)), 2);
    expect(await cols(const Size(1600, 1000)), 3);
  });
}
