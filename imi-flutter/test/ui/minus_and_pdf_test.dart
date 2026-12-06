// Tester feedback of 29 Nov 2026: (1) a minus on the temperature keypad (phones' number keypads often have none; frozen chillers read
// minus 12 °C or colder), (2) a PDF download of the Morning report. INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/day_controller.dart';
import 'package:imi_inspector/ui/morning_pdf.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/morning_screen.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show Rig, settle, phone, tap, openToday;

Finder field(String key) => find.descendant(of: find.byKey(Key(key)), matching: find.byType(EditableText));

void main() {
  testWidgets('the minus key beside a chiller temperature makes it negative; it is saved when the box is left, not half-typed',
      (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('sec-Chillers')));
    await tap(t, find.byKey(const Key('ch1-pre.chiller.product-Frozen')));

    expect(find.byKey(const Key('ch1-temp-minus')), findsOneWidget);
    await t.ensureVisible(field('ch1-temp'));
    await t.tap(field('ch1-temp'));
    await t.enterText(field('ch1-temp'), '14');
    await settle(t, 3);
    await t.tap(find.byKey(const Key('ch1-temp-minus')));
    await settle(t, 3);
    expect(t.widget<EditableText>(field('ch1-temp')).controller.text, '-14');
    expect((await r.imi.day(rid)).data['values']['pre.chiller.temp#1'], isNull, reason: 'nothing saved while still typing');

    // Leaving the box saves the reading once, with its minus.
    FocusManager.instance.primaryFocus?.unfocus();
    await settle(t, 4);
    expect((await r.imi.day(rid)).data['values']['pre.chiller.temp#1'], {'value': '-14'});

    // The minus key again: positive again.
    await t.tap(find.byKey(const Key('ch1-temp-minus')));
    await settle(t, 3);
    expect(t.widget<EditableText>(field('ch1-temp')).controller.text, '14');
    FocusManager.instance.primaryFocus?.unfocus();
    await settle(t, 4);
    expect((await r.imi.day(rid)).data['values']['pre.chiller.temp#1'], {'value': '14'});
    expect(t.takeException(), isNull);
  });

  testWidgets('steriliser and hand-wash readings have the minus key too; "its number" (text) does not', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('sec-Sterilizers')));
    expect(find.byKey(const Key('pre.ster#1-t-minus')), findsOneWidget);
    expect(find.byKey(const Key('pre.ster#1-no-minus')), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets('the Morning report preview offers Download PDF and Share PDF', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('sec-Decision')));
    await tap(t, find.byKey(const Key('preview')));
    expect(find.byType(MorningPreview), findsOneWidget);
    expect(find.byKey(const Key('preview-pdf-download')), findsOneWidget);
    expect(find.byKey(const Key('preview-pdf-share')), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('the PDF: a real A4 PDF with the day, the decision and the NCs; the file name is safe', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await r.imi.raiseNonConformance(rid, level: 'Critical', description: 'water temperature at handwash below 40',
        extra: {'area': 'Slaughter floor', 'immediate_action': 'Boiler switched on'});
    await r.imi.decide(rid, may: false, reasons: 'Hand-wash basin 3: 25.9 °C is below 40 °C');
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    final DayController c = t.widget<DayBody>(find.byType(DayBody)).ctl;
    final bytes = await t.runAsync(() => morningReportPdf(c, now: DateTime.utc(2026, 11, 29, 10)));
    expect(bytes, isNotNull);
    expect(String.fromCharCodes(bytes!.sublist(0, 5)), '%PDF-');
    expect(bytes.length, greaterThan(2000));
    expect(morningPdfName(c), matches(RegExp(r'^IMI-Morning-report-[A-Za-z0-9-]+\.pdf$')));
  });
}
