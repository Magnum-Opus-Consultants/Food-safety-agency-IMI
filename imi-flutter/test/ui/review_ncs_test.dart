// McAuley's Alpha test of 27 Nov 2026, replayed on the fake services: a hand-wash basin below 40 °C, "Slaughter may NOT commence",
// a Critical non-conformance on the hand-wash water. He reported: "The app did not allow me to review the NCs and give consent to
// slaughter". Now the Morning decision lists the day's non-conformances ("Non-conformances raised today", as Louis's mock-up), and
// says plainly what "Slaughter MAY commence" still needs (each missing answer, and the resolution after a may NOT). INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show Rig, settle, phone, tap, openToday;

Future<void> typeInto(WidgetTester t, String key, String text) async {
  final f = find.descendant(of: find.byKey(Key(key)), matching: find.byType(EditableText));
  await t.ensureVisible(f);
  await t.enterText(f, text);
  await settle(t, 3);
}

void main() {
  testWidgets('the decision lists the NCs raised today and says what MAY still needs (missing answers, then the resolution)',
      (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('sec-Decision')));

    // Nothing raised yet; MAY is off and the box says why (the questions not yet answered), not a small grey line.
    expect(find.text('Non-conformances raised today (0)'), findsOneWidget);
    expect(find.byKey(const Key('may-needs')), findsOneWidget);
    expect(find.text('To record "Slaughter MAY commence":'), findsOneWidget);
    expect(find.textContaining('• '), findsWidgets);
    expect(find.byKey(const Key('may-needs-resolution')), findsNothing, reason: 'no may NOT yet: nothing to resolve');

    // "Slaughter may NOT commence" with reasons (as McAuley did for the hand-wash basins).
    await tap(t, find.byKey(const Key('dec-not')));
    await typeInto(t, 'dec-reasons', 'Hand-wash basin 3: 25.9 °C is below 40 °C');
    await tap(t, find.byKey(const Key('dec-record')));
    expect(find.byKey(const Key('decision-now')), findsOneWidget);
    expect(find.byKey(const Key('may-needs-resolution')), findsOneWidget, reason: 'after a may NOT, MAY needs "Resolved" first');

    // A Critical non-conformance on the hand-wash water, raised from the Morning.
    await tap(t, find.byKey(const Key('raise-nc')));
    await settle(t);
    expect(find.text('Non-conformances raised today (0)'), findsWidgets, reason: 'the sheet shows the list under the form');
    await tap(t, find.byKey(const Key('sev-Critical')));
    await tap(t, find.byKey(const Key('area-Slaughter floor')));
    await tap(t, find.byKey(const Key('cat-Temperature')));
    await typeInto(t, 'nc-desc', 'water temperature at handwash below 40');
    await typeInto(t, 'nc-imm', 'Hot water switched on; basins re-checked');
    await tap(t, find.byKey(const Key('nc-save')));
    await settle(t);
    expect(find.byKey(const Key('nc-save')), findsNothing, reason: 'saved: the sheet closed');

    // Back on the decision: the NC is listed to review, with its level, area and description, and the CARs open from there.
    expect(find.text('Non-conformances raised today (1)'), findsOneWidget);
    expect(find.text('Slaughter floor: water temperature at handwash below 40'), findsOneWidget);
    expect(find.text('Immediate action: Hot water switched on; basins re-checked'), findsOneWidget);
    expect(find.byKey(const Key('raised-today-open')), findsOneWidget);
    await tap(t, find.byKey(const Key('raised-today-open')));
    await settle(t);
    expect(find.text("Today's CARs"), findsOneWidget);
    expect(find.textContaining('water temperature at handwash below 40'), findsWidgets);
    expect(t.takeException(), isNull);
  });
}
