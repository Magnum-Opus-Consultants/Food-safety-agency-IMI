// The Veritas restyle: dark mode follows the device, the sidebar (drawer on a phone, permanent on a tablet) with Sign out,
// "Mark all OK" only while something is unanswered, the Decision tab without Back, and AA contrast of every palette pair.
import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/screens/sign_in_screen.dart';
import 'package:imi_inspector/ui/theme/tokens.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show Rig, settle, phone, tablet, tap, openToday;

double _lum(Color c) {
  double f(double v) => v <= 0.04045 ? v / 12.92 : math.pow((v + 0.055) / 1.055, 2.4).toDouble();
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}

double contrast(Color a, Color b) {
  final x = _lum(a), y = _lum(b);
  return (math.max(x, y) + 0.05) / (math.min(x, y) + 0.05);
}

void main() {
  test('every text / background pair of both palettes is at least WCAG AA (4.5:1)', () {
    const white = Color(0xFFFFFFFF);
    for (final p in [ImiColors.light, ImiColors.dark]) {
      final pairs = <String, (Color, Color)>{
        'ink/surface': (p.ink, p.surface),
        'inkSoft/surface': (p.inkSoft, p.surface),
        'inkSoft/chip': (p.inkSoft, p.chip),
        'muted/surface': (p.muted, p.surface),
        'muted/chip': (p.muted, p.chip),
        'muted/noSoft': (p.muted, p.noSoft),
        'brand/surface': (p.brand, p.surface),
        'brand/chip': (p.brand, p.chip),
        'brand/brandSoft': (p.brand, p.brandSoft),
        'ink/brandSoft': (p.ink, p.brandSoft),
        'brandInk/brandFill': (p.brandInk, p.brandFill),
        'yes/yesSoft': (p.yes, p.yesSoft),
        'no/surface': (p.no, p.surface),
        'no/noSoft': (p.no, p.noSoft),
        'no/chip': (p.no, p.chip),
        'white/noFill': (white, p.noFill),
        'warn/warnSoft': (p.warn, p.warnSoft),
        'warn/surface': (p.warn, p.surface),
        'white/warnFill': (white, p.warnFill),
      };
      pairs.forEach((name, pair) {
        expect(contrast(pair.$1, pair.$2), greaterThanOrEqualTo(4.5), reason: '${p == ImiColors.dark ? 'dark' : 'light'} $name');
      });
    }
  });

  testWidgets('dark mode follows the device: dark surfaces, light ink, the green top bar', (t) async {
    phone(t);
    t.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    addTearDown(t.platformDispatcher.clearPlatformBrightnessTestValue);
    final r = Rig();
    await r.imi.signIn('inspector', 'pw');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    final ctx = t.element(find.byType(HomeScreen));
    expect(Theme.of(ctx).brightness, Brightness.dark);
    expect(Theme.of(ctx).scaffoldBackgroundColor, ImiColors.dark.surface);
    expect(Theme.of(ctx).appBarTheme.backgroundColor, ImiColors.dark.brandFill); // Louis's look: the green top bar
    expect(t.takeException(), isNull);
  });

  testWidgets('phone: the sidebar opens from the menu and signs out after a confirm; no sign-out icon in the app bar', (t) async {
    phone(t);
    final r = Rig();
    await r.imi.signIn('inspector', 'pw');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(find.byIcon(Icons.logout), findsNothing);
    expect(find.byKey(const Key('sign-out')), findsNothing);
    await t.tap(find.byTooltip('Open navigation menu'));
    await settle(t);
    expect(find.byKey(const Key('sidebar-today')), findsOneWidget);
    expect(find.byKey(const Key('sidebar-sync')), findsOneWidget);
    expect(find.text('Version 0.2.3'), findsOneWidget);
    await tap(t, find.byKey(const Key('sign-out')));
    expect(find.text('Sign out?'), findsOneWidget);
    await tap(t, find.byKey(const Key('sign-out-yes')));
    await settle(t);
    expect(find.byType(SignInScreen), findsOneWidget);
    expect(r.imi.session, isNull);
  });

  testWidgets('tablet: the sidebar is permanent', (t) async {
    tablet(t);
    final r = Rig();
    await r.imi.signIn('inspector', 'pw');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    expect(find.byKey(const Key('sidebar-today')), findsOneWidget);
    expect(find.byKey(const Key('sign-out')), findsOneWidget);
    expect(find.byTooltip('Open navigation menu'), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets('morning: "Mark all OK (N left)" only while unanswered; the Decision tab has no Back and says what to do first',
      (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    expect(find.textContaining('Mark all OK ('), findsOneWidget);
    expect(find.text('Fills in Yes or No only. Readings are never filled in for you.'), findsOneWidget);
    await tap(t, find.byKey(const Key('all-ok-Facility')));
    expect(find.byKey(const Key('all-ok-Facility')), findsNothing);
    expect(find.text('Fills in Yes or No only. Readings are never filled in for you.'), findsNothing);
    expect(find.textContaining('To do:'), findsNothing);

    await tap(t, find.byKey(const Key('sec-Decision')));
    expect(find.text('Back'), findsNothing);
    expect(find.text('Choose MAY or may NOT first.'), findsOneWidget);
    // The section chip and one heading (the section title); the panel no longer repeats it.
    expect(find.text('Decision'), findsNWidgets(2));
  });
}
