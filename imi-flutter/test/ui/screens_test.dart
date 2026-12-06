// Widget tests of the screens on invented data: FakeServices (lib/core), MorningRulesImpl (lib/rules), an in-memory PIN service.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/dev_fakes.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/screens/pin_screen.dart';
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

class Rig {
  final imi = FakeServices(delay: Duration.zero);
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);
}

Future<void> settle(WidgetTester t, [int n = 12]) async {
  for (var i = 0; i < n; i++) {
    await t.pump(const Duration(milliseconds: 60));
  }
}

void phone(WidgetTester t) {
  t.view.physicalSize = const Size(1080, 2340);
  t.view.devicePixelRatio = 2.75;
  addTearDown(t.view.reset);
}

void tablet(WidgetTester t) {
  t.view.physicalSize = const Size(2560, 1600);
  t.view.devicePixelRatio = 2.0;
  addTearDown(t.view.reset);
}

Future<void> tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pump();
  await t.tap(f);
  await settle(t, 6);
}

Future<String> openToday(Rig r) async {
  await r.imi.signIn('inspector', 'pw');
  final d = await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa());
  return d.recordId;
}

void main() {
  testWidgets('boot -> sign in -> choose PIN twice -> home with abattoirs, sync chip, no development banner', (t) async {
    phone(t);
    final r = Rig();
    await t.pumpWidget(ImiApp(services: r.bundle));
    await settle(t);
    expect(find.text('Sign in'), findsWidgets);
    expect(find.textContaining('Development: invented data only'), findsNothing);
    expect(find.textContaining('Version'), findsNothing, reason: 'no version number on the sign-in page (Ethan, 29 Nov 2026)');
    expect(find.text('IMI Inspector'), findsOneWidget);

    await tap(t, find.byKey(const Key('sign-in-go')));
    expect(find.text('Type your login name and your password.'), findsOneWidget);
    expect(find.text('Login'), findsOneWidget); // Veritas-style popup
    await tap(t, find.byKey(const Key('sign-in-alert-ok')));

    await t.enterText(find.byKey(const Key('login')), 'inspector');
    await t.enterText(find.byKey(const Key('password')), 'secret');
    await tap(t, find.byKey(const Key('sign-in-go')));
    expect(find.text('Choose a PIN'), findsOneWidget);

    for (final d in '1234'.split('')) {
      await t.tap(find.byKey(Key('pin-key-$d')));
    }
    await t.pump();
    await t.tap(find.byKey(const Key('pin-ok')));
    await settle(t);
    expect(find.text('Type the PIN again'), findsOneWidget);
    for (final d in '1234'.split('')) {
      await t.tap(find.byKey(Key('pin-key-$d')));
    }
    await t.tap(find.byKey(const Key('pin-ok')));
    await settle(t);

    expect(find.byType(HomeScreen), findsOneWidget);
    expect(find.text('PR-ALPHA'), findsOneWidget);
    expect(find.text("Open today's day"), findsWidgets);
    expect(find.byKey(const Key('sync-chip')), findsOneWidget);
    expect(await r.pin.hasPin(pinOwner(r.imi.session)), isTrue);
  });

  testWidgets('wrong PIN shows the tries left', (t) async {
    phone(t);
    final r = Rig();
    await r.imi.signIn('inspector', 'pw');
    await r.pin.setPin(pinOwner(r.imi.session), '1234');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const PinScreen(set: false)));
    await settle(t);
    for (final d in '9999'.split('')) {
      await t.tap(find.byKey(Key('pin-key-$d')));
    }
    await t.tap(find.byKey(const Key('pin-ok')));
    await settle(t);
    expect(find.text('Wrong PIN. 4 tries left.'), findsOneWidget);
  });

  testWidgets("home: open today's day shows the three big parts and raise NC", (t) async {
    phone(t);
    final r = Rig();
    await r.imi.signIn('inspector', 'pw');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    await tap(t, find.byKey(const Key('open-PR-ALPHA')));
    expect(find.byType(DayScreen), findsOneWidget);
    expect(find.text('MORNING'), findsOneWidget);
    expect(find.text('PRODUCTION'), findsOneWidget);
    expect(find.text('END OF DAY'), findsOneWidget);
    expect(find.byKey(const Key('raise-nc')), findsOneWidget);
  });

  testWidgets('morning: sections come from the form JSON; answers colour; may NOT needs reasons', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));

    // Section names are the definition's own.
    for (final s in ['Facility', 'Chillers', 'Sterilizers', 'Ante-mortem', 'Decision']) {
      expect(find.byKey(Key('sec-$s')), findsOneWidget, reason: s);
    }
    expect(find.text('Facility clean?'), findsOneWidget);

    await tap(t, find.byKey(const Key('yn-pre.facility-no')));
    expect((await r.imi.day(rid)).data['values']['pre.facility#1'], {'answer': 'no'});
    expect(find.text('Photo wanted (photos come in a later version).'), findsOneWidget);

    // All OK answers only the unanswered yes/no questions of the section.
    await tap(t, find.byKey(const Key('all-ok-Facility')));
    final vals = (await r.imi.day(rid)).data['values'] as Map;
    expect(vals['pre.water_supply#1'], {'answer': 'yes'});
    expect(vals['pre.facility#1'], {'answer': 'no'});

    // Chillers render one card per chiller of the day (2).
    await tap(t, find.byKey(const Key('sec-Chillers')));
    expect(find.byKey(const Key('chiller-1')), findsOneWidget);
    expect(find.byKey(const Key('chiller-2')), findsOneWidget);

    await tap(t, find.byKey(const Key('sec-Decision')));
    expect(find.byKey(const Key('still-missing')), findsOneWidget);
    expect(find.byKey(const Key('not-in-order')), findsOneWidget);
    await tap(t, find.byKey(const Key('dec-not')));
    final record = find.byKey(const Key('dec-record'));
    await t.ensureVisible(record);
    expect(t.widget<FilledButton>(find.descendant(of: record, matching: find.byType(FilledButton))).onPressed, isNull);
    await t.enterText(find.descendant(of: find.byKey(const Key('dec-reasons')), matching: find.byType(EditableText)), 'Facility not clean');
    await settle(t, 3);
    await tap(t, record);
    final d = await r.imi.day(rid);
    expect((d.data['decisions'] as List).last['verdict'], 'not');
    expect(find.byKey(const Key('decision-now')), findsOneWidget);
  });

  testWidgets('security: signed in but no PIN on the device -> password sign-in, never "Choose a PIN"', (t) async {
    phone(t);
    final r = Rig();
    await r.imi.signIn('inspector', 'secret'); // signed in, but no PIN was ever chosen (e.g. the app was closed first)
    await t.pumpWidget(ImiApp(services: r.bundle));
    await settle(t);
    expect(find.text('Choose a PIN'), findsNothing, reason: 'nobody may set a PIN without the password');
    expect(find.byKey(const Key('sign-in-alert')), findsOneWidget);
    expect(find.textContaining('Please sign in again'), findsOneWidget);
    expect(r.imi.session, isNull, reason: 'the sign-in on this device is forgotten');
  });

  testWidgets('raise non-conformance: closing with something entered asks first; Keep editing keeps it, Discard closes', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    // Nothing entered: closes at once.
    await tap(t, find.byKey(const Key('raise-nc')));
    await settle(t);
    await tap(t, find.byKey(const Key('nc-close')));
    await settle(t);
    expect(find.byKey(const Key('nc-save')), findsNothing);
    // Something entered: asks.
    await tap(t, find.byKey(const Key('raise-nc')));
    await settle(t);
    await tap(t, find.byKey(const Key('sev-Minor')));
    await tap(t, find.byKey(const Key('nc-close')));
    await settle(t);
    expect(find.byKey(const Key('nc-discard-dialog')), findsOneWidget);
    await tap(t, find.byKey(const Key('nc-keep')));
    await settle(t);
    expect(find.byKey(const Key('nc-save')), findsOneWidget, reason: 'Keep editing leaves the form open with the choice kept');
    // The device's Back asks too.
    await t.binding.handlePopRoute();
    await settle(t);
    expect(find.byKey(const Key('nc-discard-dialog')), findsOneWidget);
    await tap(t, find.byKey(const Key('nc-discard')));
    await settle(t);
    expect(find.byKey(const Key('nc-save')), findsNothing);
    expect(await r.imi.cars(rid), isEmpty, reason: 'nothing was raised');
  });

  testWidgets('raise non-conformance: save needs level, area, category, description; Critical says it does not stop the line',
      (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('raise-nc')));
    await settle(t);
    FilledButton save() => t.widget<FilledButton>(find.descendant(of: find.byKey(const Key('nc-save')), matching: find.byType(FilledButton)));
    expect(save().onPressed, isNull);
    await tap(t, find.byKey(const Key('sev-Critical')));
    expect(find.textContaining('It does not stop the line by itself'), findsOneWidget);
    await tap(t, find.byKey(const Key('area-Chiller')));
    await tap(t, find.byKey(const Key('cat-Hygiene')));
    await t.enterText(find.descendant(of: find.byKey(const Key('nc-desc')), matching: find.byType(EditableText)), 'Blood on the floor');
    await settle(t, 2);
    expect(save().onPressed, isNull, reason: 'immediate action required for Critical');
    await t.enterText(find.descendant(of: find.byKey(const Key('nc-imm')), matching: find.byType(EditableText)), 'Cleaned');
    await settle(t, 2);
    expect(save().onPressed, isNotNull);
    await tap(t, find.byKey(const Key('nc-save')));
    final cars = await r.imi.cars(rid);
    expect(cars.single['level'], 'Critical');
    expect(cars.single['area'], 'Chiller');
  });

  testWidgets('tablet 2560x1600: day parts side by side and morning two-pane, no overflow', (t) async {
    tablet(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    final m = t.getTopLeft(find.byKey(const Key('part-morning')));
    final p = t.getTopLeft(find.byKey(const Key('part-production')));
    expect(m.dy, p.dy);
    expect(p.dx, greaterThan(m.dx));
    await tap(t, find.byKey(const Key('part-morning')));
    expect(find.byType(VerticalDivider), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  test('words: answer names and texts as the web phone', () {
    final form = FakeServices.form();
    expect(answerName(form, 'pre.ster#2'), 'Sterilizer reading 2');
    expect(answerName(form, 'pre.chiller.clean#1'), 'Chiller 1: Clean');
    expect(answerText({'number': '3', 'value': '81.5'}), 'number 3, reading 81,5');
    expect(readingText('6', 'max', 7, '°C')!.ok, isTrue);
    expect(readingText('6', 'max', 7, '°C')!.text, 'OK: 6 °C (limit 7 °C)');
    expect(readingText('7.01', 'max', 7, '°C')!.text, 'Over the limit: 7,01 °C (limit 7 °C)');
    expect(displayLabel('Chiller: clean?', inChiller: true), 'Clean?');
    expect(displayLabel('Welfare problem? (Yes = problem)'), 'Welfare problem?');
    expect(parseReading('1.234').$2, 'too_many_decimals');
    expect(clip('abcdef', 3), 'abc');
    expect(reasonText['signature_required'], isNotNull);
  });
}
