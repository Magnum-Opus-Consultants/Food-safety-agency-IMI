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

void main() {
  for (final k in cases) {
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
