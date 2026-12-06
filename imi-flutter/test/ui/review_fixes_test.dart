// Review fixes: End of day gating and pending/refused close, the day's OWN form, reload after sync, Morning selection kept over
// reloads, no duplicate sends, reading validation.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/day_controller.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/morning_items.dart' show readingRefusal;
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show Rig, settle, phone, tablet, tap, openToday;

/// A small form version the day was opened on (two yes/no questions), different from the abattoir's current form.
Map<String, dynamic> tinyForm() => {
      'form_version_id': FakeServices.formVersionId,
      'form_code': 'RM-MORNING',
      'title': 'Tiny Morning (test)',
      'version_no': 1,
      'items': [
        {'item_key': 'pre.a', 'section': 'Only', 'label': 'A clean?', 'kind': 'yes_no', 'fail_value': 'no', 'required': true},
        {'item_key': 'pre.b', 'section': 'Only', 'label': 'B clean?', 'kind': 'yes_no', 'fail_value': 'no', 'required': true},
      ],
    };

int sentFor(Rig r, String itemKey) =>
    r.imi.sent.where((m) => m['type'] == 'entry.set' && (m['payload'] as Map)['item_key'] == itemKey).length;

void main() {
  testWidgets('end of day: no pad until a current decision and a complete Morning; pending until the server accepts', (t) async {
    phone(t);
    final r = Rig();
    r.imi.forms[FakeServices.formVersionId] = tinyForm();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-eod')));

    expect(find.byKey(const Key('eod-blocked')), findsOneWidget);
    expect(find.text('Record the decision first.'), findsOneWidget);
    expect(find.byKey(const Key('sig-pad')), findsNothing);

    await r.imi.setAnswer(rid, 'pre.a', 'yes');
    await r.imi.decide(rid, may: false, reasons: 'B not checked');
    await settle(t);
    expect(find.text('1 item still missing.'), findsOneWidget);
    expect(find.byKey(const Key('sig-pad')), findsNothing);

    await r.imi.setAnswer(rid, 'pre.b', 'yes');
    await settle(t);
    expect(find.text('Answers changed after the decision — record it again'), findsNothing);
    expect(find.text('Answers changed after the decision — record it again.'), findsOneWidget);
    expect(find.byKey(const Key('sig-pad')), findsNothing);

    await r.imi.decide(rid, may: true);
    await settle(t);
    expect(find.byKey(const Key('eod-blocked')), findsNothing);
    final pad = find.byKey(const Key('sig-pad'));
    await t.ensureVisible(pad);
    await t.drag(pad, const Offset(120, 30));
    await settle(t, 3);
    await tap(t, find.byKey(const Key('eod-submit')));
    await tap(t, find.byKey(const Key('eod-confirm')));
    await t.runAsync(() => Future.delayed(const Duration(milliseconds: 300)));
    await settle(t);
    expect((await r.imi.day(rid)).data['closed'], isNotNull);
    expect(find.byKey(const Key('eod-pending')), findsOneWidget);
    expect(find.byKey(const Key('eod-submitted')), findsNothing);

    await r.imi.syncNow();
    await settle(t);
    expect(find.byKey(const Key('eod-pending')), findsNothing);
    expect(find.byKey(const Key('eod-submitted')), findsOneWidget);
  });

  testWidgets('end of day: a close the server refuses is shown and the day is open again', (t) async {
    phone(t);
    final r = Rig();
    r.imi.forms[FakeServices.formVersionId] = tinyForm();
    final rid = await openToday(r);
    await r.imi.setAnswer(rid, 'pre.a', 'yes');
    await r.imi.setAnswer(rid, 'pre.b', 'yes');
    await r.imi.decide(rid, may: true);
    await r.imi.closeDaySigned(rid, signaturePng: 'data:image/png;base64,x');
    r.imi.refuseCloseOnSync = 'decision_out_of_date'; // the sync started when the day opens is refused
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-eod')));
    expect(find.byKey(const Key('eod-refused')), findsOneWidget);
    expect(find.byKey(const Key('eod-submitted')), findsNothing);
    expect((await r.imi.day(rid)).data['closed'], isNull);
  });

  testWidgets("the day is judged by its OWN form version (with its pinned numbers), not the abattoir's current form", (t) async {
    phone(t);
    final r = Rig();
    r.imi.forms[FakeServices.formVersionId] = tinyForm();
    final rid = await openToday(r);
    expect((await r.imi.currentForm(FakeServices.abattoirList.first.id))!['title'], isNot('Tiny Morning (test)'));
    expect((await r.imi.formFor(rid))!['settings'], {'pre.ster': 5, 'pre.hw': 5});

    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    expect(find.byKey(const Key('sec-Only')), findsOneWidget);
    expect(find.byKey(const Key('sec-Facility')), findsNothing);
    expect(find.text('A clean?'), findsOneWidget);
  });

  testWidgets('morning: a background sync keeps the chosen section, verdict and typed reasons (also across a layout change)', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('sec-Decision')));
    await tap(t, find.byKey(const Key('dec-not')));
    final reasons = find.descendant(of: find.byKey(const Key('dec-reasons')), matching: find.byType(EditableText));
    await t.enterText(reasons, 'Floor dirty');
    await settle(t, 3);

    // Another answer arrives and a sync finishes while the inspector is on Decision.
    await r.imi.setAnswer(rid, 'pre.facility', 'yes');
    await r.imi.syncNow();
    await settle(t);
    expect(find.byKey(const Key('dec-record')), findsOneWidget);
    expect(find.text('Facility clean?'), findsNothing);
    expect(find.text('Floor dirty'), findsOneWidget);

    tablet(t);
    await settle(t);
    expect(find.byKey(const Key('dec-record')), findsOneWidget);
    expect(find.text('Floor dirty'), findsOneWidget);
    final record = find.byKey(const Key('dec-record'));
    await t.ensureVisible(record);
    expect(t.widget<FilledButton>(find.descendant(of: record, matching: find.byType(FilledButton))).onPressed, isNotNull,
        reason: 'the chosen "may NOT" and its reasons survived');
  });

  testWidgets('morning: tapping the answer already chosen, or All OK, never sends an answer again', (t) async {
    phone(t);
    final r = Rig();
    final rid = await openToday(r);
    await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
    await settle(t);
    await tap(t, find.byKey(const Key('part-morning')));
    await tap(t, find.byKey(const Key('yn-pre.facility-yes')));
    await tap(t, find.byKey(const Key('yn-pre.facility-yes')));
    await tap(t, find.byKey(const Key('yn-pre.facility-yes')));
    expect(sentFor(r, 'pre.facility'), 1);

    await r.imi.syncNow(); // a reload rebuilds every item: nothing is re-sent
    await settle(t);
    expect(sentFor(r, 'pre.facility'), 1);

    final before = r.imi.sent.length;
    await tap(t, find.byKey(const Key('all-ok-Facility')));
    expect(sentFor(r, 'pre.facility'), 1, reason: 'All OK answers only the unanswered questions');
    final vals = (await r.imi.day(rid)).data['values'] as Map;
    final answeredByAllOk = r.imi.sent.length - before;
    expect(answeredByAllOk, greaterThan(0));
    expect(r.imi.sent.skip(before).map((m) => (m['payload'] as Map)['item_key']).toSet().length, answeredByAllOk,
        reason: 'each question once');
    expect(vals['pre.facility#1'], {'answer': 'yes'});
  });

  test('day controller reloads the day and its CARs when a sync finishes, and stops after dispose', () async {
    final r = Rig();
    final rid = await openToday(r);
    final ctl = DayController(imi: r.imi, rules: const MorningRulesImpl(), recordId: rid);
    await ctl.load();
    expect(ctl.view.value('pre.facility#1'), isNull);
    expect(ctl.cars, isEmpty);

    await r.imi.setAnswer(rid, 'pre.facility', 'no'); // e.g. merged from the server
    await r.imi.raiseNonConformance(rid, level: 'Major', description: 'Something');
    await r.imi.syncNow();
    await Future<void>.delayed(Duration.zero);
    await Future<void>.delayed(Duration.zero);
    expect(ctl.view.value('pre.facility#1'), {'answer': 'no'});
    expect(ctl.cars, hasLength(1));

    ctl.dispose();
    await r.imi.setAnswer(rid, 'pre.facility', 'yes');
    await r.imi.syncNow();
    await Future<void>.delayed(Duration.zero);
    expect(ctl.view.value('pre.facility#1'), {'answer': 'no'});
  });

  /// A one-item form version: the notifiable disease item with [diseases] as its list.
  Map<String, dynamic> diseaseForm(List<String> diseases) => {
        'form_version_id': FakeServices.formVersionId,
        'form_code': 'RM-MORNING',
        'title': 'Disease Morning (test)',
        'version_no': 3,
        'items': [
          {'item_key': 'am.notifiable', 'section': 'Ante-mortem', 'label': 'Notifiable disease: none, suspected or confirmed',
              'kind': 'notifiable', 'options': ['none', 'suspected', 'confirmed'], 'disease_list': diseases},
        ],
      };

  for (final (withOther, diseases) in [
    (true, ['Brucellosis', 'Tuberculosis', 'Other']), // forms v1/v2
    (false, ['Anthrax', 'Foot and mouth disease']), // an official list with no "Other" (v3)
  ]) {
    testWidgets('notifiable disease: the "Other: type the name" box ${withOther ? 'shows' : 'is hidden'} when the list '
        '${withOther ? 'has' : 'has no'} "Other"', (t) async {
      phone(t);
      final r = Rig();
      r.imi.forms[FakeServices.formVersionId] = diseaseForm(diseases);
      final rid = await openToday(r);
      await r.imi.setAnswer(rid, 'am.notifiable', {'status': 'suspected', 'disease': ''});
      await t.pumpWidget(ImiApp(services: r.bundle, home: DayScreen(recordId: rid)));
      await settle(t);
      await tap(t, find.byKey(const Key('part-morning')));
      // The list's names are the chips; "Other" is never a chip (it is the typed box).
      for (final d in diseases.where((x) => x != 'Other')) {
        expect(find.byKey(Key('disease-$d')), findsOneWidget, reason: d);
      }
      expect(find.byKey(const Key('disease-Other')), findsNothing);
      expect(find.text('Other disease: type the name'), withOther ? findsOneWidget : findsNothing);
      expect(find.text('Use this name'), withOther ? findsOneWidget : findsNothing);
    });
  }

  test('a typed reading the rules refuse is not saved (not a number, too many decimals)', () {
    expect(readingRefusal('abc'), startsWith('Not a number'));
    expect(readingRefusal('1e3'), startsWith('Not a number'));
    expect(readingRefusal('81.999'), startsWith('At most 2 decimals'));
    expect(readingRefusal('81,5'), isNull);
    expect(readingRefusal(''), isNull);
  });
}
