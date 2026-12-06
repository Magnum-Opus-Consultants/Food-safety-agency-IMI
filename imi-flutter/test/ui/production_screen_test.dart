// The Production screen on invented data (FakeServices with the design's production definition and the invented abattoirs' lines and
// tiers): every control, the exact entry.set / vet.marked messages it queues, the flags and their pre-filled non-conformance, the open
// items before "Production complete", the lock, the day screen's part state and the End of day totals.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/dev_fakes.dart';
import 'package:imi_inspector/ui/production_ui.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

class Rig {
  final imi = FakeServices(delay: Duration.zero);
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);

  /// The entry.set / vet.marked messages queued so far (payloads), newest last.
  List<Map<String, dynamic>> prodSent() => [
        for (final m in imi.sent)
          if ((m['type'] == 'entry.set' && (m['payload'] as Map)['item_key'].toString().startsWith('prod.')) || m['type'] == 'vet.marked')
            {'type': m['type'], ...(m['payload'] as Map).cast<String, dynamic>(), 'message_id': m['message_id']}
      ];

  Map<String, dynamic> last() {
    final l = prodSent().last;
    return {...l}
      ..remove('message_id')
      ..remove('type');
  }
}

Future<void> settle(WidgetTester t, [int n = 10]) async {
  for (var i = 0; i < n; i++) {
    await t.pump(const Duration(milliseconds: 60));
  }
}

void phone(WidgetTester t) {
  t.view.physicalSize = const Size(1080, 2340);
  t.view.devicePixelRatio = 2.75;
  addTearDown(t.view.reset);
}

Future<void> tapKey(WidgetTester t, String key) async {
  final f = find.byKey(Key(key));
  expect(f, findsWidgets, reason: 'no widget with key $key');
  final inner = find.descendant(of: f.first, matching: find.byWidgetPredicate((w) => w is ButtonStyleButton || w is InkWell));
  final target = inner.evaluate().isNotEmpty ? inner.first : f.first;
  await t.ensureVisible(target);
  await t.pump();
  await t.tap(target);
  await settle(t, 6);
}

bool enabled(WidgetTester t, String key) {
  final w = t.widget(find.descendant(of: find.byKey(Key(key)), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).first);
  return (w as ButtonStyleButton).onPressed != null;
}

Finder field(String key) {
  final f = find.byKey(Key(key));
  final inner = find.descendant(of: f, matching: find.byType(EditableText));
  return inner.evaluate().isNotEmpty ? inner.first : f;
}

/// Types and leaves the box (the app saves a box when it is left).
Future<void> typeAndLeave(WidgetTester t, String key, String text) async {
  final f = field(key);
  await t.ensureVisible(f);
  await t.pump();
  await t.tap(f);
  await t.pump();
  await t.enterText(f, text);
  await settle(t, 2);
  FocusManager.instance.primaryFocus?.unfocus();
  await settle(t, 6);
}

Future<void> typeOnly(WidgetTester t, String key, String text) async {
  final f = field(key);
  await t.ensureVisible(f);
  await t.pump();
  await t.enterText(f, text);
  await settle(t, 3);
}

/// Picks a condition / offal item in a search pick-list: types, then taps the match.
Future<void> pick(WidgetTester t, String prefix, String typed, String option) async {
  await typeOnly(t, '$prefix-search', typed);
  await tapKey(t, '$prefix-opt-$option');
}

Future<(Rig, String)> today({int abattoir = 0, bool may = true}) async {
  final r = Rig();
  await r.imi.signIn('inspector', 'pw');
  final d = await r.imi.openDay(FakeServices.abattoirList[abattoir].id, todaySa());
  if (may) await r.imi.decide(d.recordId, may: true);
  return (r, d.recordId);
}

/// A fresh app on the day (the previous app torn down first: the navigator key is global), then Production.
Future<void> openDay(WidgetTester t, Rig r, String rid) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
  await t.pumpWidget(ImiApp(key: UniqueKey(), services: r.bundle, home: DayScreen(recordId: rid)));
  await settle(t);
}

Future<void> openProduction(WidgetTester t, Rig r, String rid) async {
  await openDay(t, r, rid);
  await tapKey(t, 'part-production');
}

void main() {
  tearDown(() => ProductionUi.nowMicros = () => DateTime.now().microsecondsSinceEpoch);

  testWidgets('counts: line picker, head count per species with unit hints, units in the live line; the exact prod.count message',
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    expect(find.byKey(const Key('p-tabs')), findsOneWidget);
    expect(find.text('Counts'), findsOneWidget);
    expect(find.text('Stun and bleed'), findsOneWidget);
    expect(find.text('Detained / disease'), findsOneWidget);
    expect(find.textContaining('Schedule 8 · red meat'), findsOneWidget);
    expect(find.text('Which slaughter line?'), findsOneWidget);
    expect(find.text('Slaughtered today · Cattle line'), findsOneWidget);
    expect(find.text('Calves (2 = 1 unit)'), findsOneWidget);

    await typeAndLeave(t, 'head-Cattle', '12');
    expect(r.last(), {'item_key': 'prod.count', 'slot': 101, 'data': {'line': 1, 'species': 'Cattle', 'head': 12}});
    await typeAndLeave(t, 'head-Calves', '3');
    expect(r.last(), {'item_key': 'prod.count', 'slot': 102, 'data': {'line': 1, 'species': 'Calves', 'head': 3}});
    expect(find.textContaining('This line: 15 head = 13,5 units'), findsOneWidget);
    expect(find.textContaining('Cattle ●', findRichText: true), findsOneWidget, reason: 'the dot: the species has entries');
    expect(find.textContaining('Calves ●', findRichText: true), findsOneWidget);
    expect(find.textContaining('Horses ●', findRichText: true), findsNothing);

    // Not a whole number: not saved, said under the box.
    final before = r.prodSent().length;
    await typeAndLeave(t, 'head-Horses', '2.5');
    expect(r.prodSent().length, before);
    expect(find.text('Whole number, 0 or more: NOT saved.'), findsOneWidget);

    // Emptied: the row is removed (data null).
    await typeAndLeave(t, 'head-Calves', '');
    expect(r.last(), {'item_key': 'prod.count', 'slot': 102, 'data': null});

    // Another line: its own species and slots (line 2 * 100 + species index 4).
    await tapKey(t, 'line-2');
    expect(find.text('Slaughtered today · Sheep and goat line'), findsOneWidget);
    await typeAndLeave(t, 'head-Sheep', '60');
    expect(r.last(), {'item_key': 'prod.count', 'slot': 204, 'data': {'line': 2, 'species': 'Sheep', 'head': 60}});
    expect(find.textContaining('Also recorded today: Cattle line'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('carcasses and offal: condition picker, Add, Remove, "No ... condemned today" and its undo; red flag when more than slaughtered',
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await typeAndLeave(t, 'head-Cattle', '2');

    expect(enabled(t, 'carc-add'), isFalse);
    await pick(t, 'carc-cond', 'cyst', 'Cysticercosis');
    expect(find.byKey(const Key('carc-cond-value')), findsOneWidget);
    await typeOnly(t, 'carc-n', '3');
    expect(enabled(t, 'carc-add'), isTrue);
    await tapKey(t, 'carc-add');
    expect(r.last(), {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': {'line': 1, 'species': 'Cattle', 'condition': 'Cysticercosis', 'number': 3}});
    expect(find.text('3 × Cysticercosis'), findsOneWidget);
    expect(find.text('More whole carcasses condemned (3) than slaughtered (2).'), findsOneWidget);
    await tapKey(t, 'carc-del-1');
    expect(r.last(), {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': null});

    // "No carcasses condemned today": a row with none:true; tapped again: removed.
    await tapKey(t, 'no-carc');
    expect(r.last(), {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': {'line': 1, 'species': 'Cattle', 'none': true}});
    expect(find.text('No carcasses condemned today: recorded (tap to undo)'), findsOneWidget);
    await tapKey(t, 'no-carc');
    expect(r.last(), {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': null});

    // A real condemnation after "none": the none row goes.
    await tapKey(t, 'no-carc');
    await pick(t, 'carc-cond', 'abs', 'Abscessation');
    await typeOnly(t, 'carc-n', '1');
    await tapKey(t, 'carc-add');
    final sent = r.prodSent();
    expect(sent[sent.length - 2]['data'], {'line': 1, 'species': 'Cattle', 'condition': 'Abscessation', 'number': 1});
    expect(sent[sent.length - 2]['slot'], 2);
    expect(r.last(), {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': null});

    // Offal: "No offal condemned today" first, then item, condition, how many (the none row goes).
    await tapKey(t, 'no-off');
    expect(r.last(), {'item_key': 'prod.offal_condemnation', 'slot': 1, 'data': {'line': 1, 'species': 'Cattle', 'none': true}});
    await pick(t, 'off-item', 'liv', 'Livers');
    await pick(t, 'off-cond', 'fasc', 'Fascioliasis');
    await typeOnly(t, 'off-n', '2');
    await tapKey(t, 'off-add');
    final s2 = r.prodSent();
    expect({...s2[s2.length - 2]}..remove('message_id')..remove('type'), {
      'item_key': 'prod.offal_condemnation', 'slot': 2,
      'data': {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 2}
    });
    expect(r.last(), {'item_key': 'prod.offal_condemnation', 'slot': 1, 'data': null});
    expect(find.text('2 × Livers · Fascioliasis'), findsOneWidget);
    expect(find.byKey(const Key('no-off')), findsNothing, reason: 'offered only while there is no offal entry');
    expect(t.takeException(), isNull);
  });

  testWidgets('low tier: the post-mortem question; medium: checks twice a shift (value + OK); high: the scheduled checks', (t) async {
    phone(t);
    var (r, rid) = await today();
    await openProduction(t, r, rid);
    expect(find.text('Post-mortem inspection done on all carcasses on this line today?'), findsOneWidget);
    await tapKey(t, 'pm-done-yes');
    expect(r.last(), {'item_key': 'prod.post_mortem_done', 'slot': 1, 'data': {'line': 1, 'answer': 'yes'}});

    (r, rid) = await today(abattoir: 1); // Bravo: medium
    await openProduction(t, r, rid);
    expect(find.textContaining('Checks · twice a shift · Cattle line'), findsOneWidget);
    expect(find.text('Shift 1 · 08:00'), findsWidgets);
    await typeOnly(t, 'check-ster1-value', '84,5');
    await tapKey(t, 'check-ster1-yes');
    expect(r.last(), {'item_key': 'prod.scheduled_check', 'slot': 101, 'data': {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84.5}});
    await tapKey(t, 'check-bone1-no');
    expect(r.last(), {'item_key': 'prod.scheduled_check', 'slot': 102, 'data': {'line': 1, 'check': 'bone1', 'ok': 'no', 'value': null}});

    (r, rid) = await today(abattoir: 2); // Charlie: high
    await openProduction(t, r, rid);
    expect(find.textContaining('Scheduled checks · one tap each · Line 1'), findsOneWidget);
    expect(find.text('Thermo-control (chiller)'), findsOneWidget);
    expect(find.text('Dispatch check'), findsOneWidget);
    expect(find.byKey(const Key('check-disp-value')), findsNothing, reason: 'no unit: no reading box');
    expect(find.byKey(const Key('one-line')), findsOneWidget, reason: 'one line: no picker');
    expect(t.takeException(), isNull);
  });

  testWidgets('stun-to-bleed: the stopwatch rounds UP to 0.01 s, over 60 s is red with a pre-filled non-conformance; typed seconds',
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await tapKey(t, 'psec-sb');
    expect(find.text('From the stun to the bleeding cut: 60 seconds at most (red meat regulation 74(1)).'), findsOneWidget);

    var clock = 1000000000;
    ProductionUi.nowMicros = () => clock;
    await tapKey(t, 'sw-start');
    clock += 61231000; // 61.231 s
    await tapKey(t, 'sw-stop');
    expect(find.text('61,24 s'), findsOneWidget, reason: 'rounded UP');
    await tapKey(t, 'sb-add');
    expect(r.last(), {'item_key': 'prod.stun_to_bleed', 'slot': 1, 'data': {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'}});
    expect(find.textContaining('Cattle · 61,24 s · OVER the limit of 60 s', findRichText: true), findsOneWidget);

    await tapKey(t, 'sb-nc-1');
    expect(find.text('Raise non-conformance'), findsWidgets);
    final desc = t.widget<EditableText>(find.descendant(of: find.byKey(const Key('nc-desc')), matching: find.byType(EditableText)));
    expect(desc.controller.text, 'Stun-to-bleed 61,24 s on Cattle, limit 60 s (red meat regulation 74(1)).');
    expect(find.text('✓ Stunning'), findsOneWidget, reason: 'area pre-filled');
    expect(find.text('✓ Animal welfare'), findsOneWidget, reason: 'category pre-filled');
    await tapKey(t, 'nc-close');
    await settle(t);

    // Typed by hand: a comma is a dot; more than 2 decimals is refused.
    await typeOnly(t, 'sb-typed', '1.234');
    expect(find.text('Use at most 2 decimals (for example 7.25)'), findsOneWidget);
    expect(enabled(t, 'sb-add'), isFalse);
    await typeOnly(t, 'sb-typed', '45,5');
    expect(find.text('45,50 s: within 60 s'), findsOneWidget);
    await tapKey(t, 'sb-add');
    expect(r.last(), {'item_key': 'prod.stun_to_bleed', 'slot': 2, 'data': {'species': 'Cattle', 'seconds': 45.5, 'source': 'typed'}});
    await tapKey(t, 'sb-del-2');
    expect(r.last(), {'item_key': 'prod.stun_to_bleed', 'slot': 2, 'data': null});
    expect(t.takeException(), isNull);
  });

  testWidgets('bleeding: below the minimum is flagged red with a pre-filled non-conformance; goats have no limit; the note', (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await tapKey(t, 'psec-sb');
    expect(find.byKey(const Key('bleed-tbc')), findsOneWidget);
    expect(find.textContaining('Minimum or maximum: to be confirmed with McAuley'), findsOneWidget);
    expect(find.text('Goats are not named in regulation 75: no limit is applied to them until confirmed.'), findsOneWidget);
    expect(find.textContaining('How many animals are sampled'), findsOneWidget);

    await typeOnly(t, 'bleed-typed', '7');
    expect(find.text('7 minutes: BELOW 8 minutes (flagged)'), findsOneWidget);
    await tapKey(t, 'bleed-add');
    expect(r.last(), {'item_key': 'prod.bleeding', 'slot': 1, 'data': {'species': 'Cattle', 'value': 7, 'unit': 'minutes'}});
    expect(find.text('BELOW 8 minutes: flagged', findRichText: true), findsNothing);
    expect(find.textContaining('BELOW 8 minutes: flagged', findRichText: true), findsOneWidget);
    await tapKey(t, 'bleed-nc-1');
    final desc = t.widget<EditableText>(find.descendant(of: find.byKey(const Key('nc-desc')), matching: find.byType(EditableText)));
    expect(desc.controller.text, 'Bleeding time 7 minutes on Cattle, below 8 minutes.');
    expect(find.text('✓ Bleeding'), findsOneWidget);
    await tapKey(t, 'nc-close');
    await settle(t);

    await tapKey(t, 'blsel-Goats');
    await typeOnly(t, 'bleed-typed', '3');
    expect(find.text('3 minutes: no limit for Goats in regulation 75 (to be confirmed)'), findsOneWidget);
    await tapKey(t, 'bleed-add');
    expect(r.last()['data'], {'species': 'Goats', 'value': 3, 'unit': 'minutes'});
    expect(find.textContaining('no limit set', findRichText: true), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets("detained: add, the open count, the vet's decision (vet.marked, marked for the vet); partially condemned needs the portion",
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await tapKey(t, 'psec-det');
    expect(find.text('Detained for the vet'), findsOneWidget);
    await typeOnly(t, 'det-no', '112');
    await typeOnly(t, 'det-reason', 'Lesions in the liver, for the vet');
    await tapKey(t, 'det-add');
    expect(r.last(), {'item_key': 'prod.detained', 'slot': 1, 'data': {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Lesions in the liver, for the vet'}});
    final detMsg = r.prodSent().last['message_id'];
    expect(find.text('1 open'), findsOneWidget);
    expect(find.text('Waiting for the vet'), findsOneWidget);
    expect(find.textContaining('still waiting for the vet. That does not block the rest of the record.'), findsOneWidget);

    expect(enabled(t, 'det-record-1'), isFalse);
    await tapKey(t, 'detdec-1-partially_condemned');
    await tapKey(t, 'detvet-1-p-1');
    await tapKey(t, 'det-paper-1-yes');
    expect(enabled(t, 'det-record-1'), isFalse, reason: 'partially condemned: the portion is required');
    await typeOnly(t, 'det-portion-1', 'Left liver lobe');
    expect(enabled(t, 'det-record-1'), isTrue);
    await tapKey(t, 'det-record-1');
    final vm = r.prodSent().last;
    expect(vm['type'], 'vet.marked');
    expect({...vm}..remove('message_id')..remove('type'), {
      'detention_message_id': detMsg, 'vet_id': 'p-1', 'mode': 'inspector_for_vet', 'paper_signed': true,
      'outcome': 'partially_condemned', 'portion': 'Left liver lobe',
    });
    expect(find.text('0 open'), findsOneWidget);
    expect(find.textContaining('entered by the inspector for Sam Vet (invented)', findRichText: true), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('the production notifiable question (same card as the Morning) and a condemnation on the trigger list raise the alert',
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await tapKey(t, 'psec-det');
    expect(find.text('Suspected or confirmed notifiable disease found during inspection?'), findsOneWidget);
    expect(find.textContaining('A condemnation of Brucellosis, Lumpy Skin Disease, Swine Fever or Tuberculosis raises the same alert'), findsOneWidget);
    await tapKey(t, 'pnotif-suspected');
    expect(r.last(), {'item_key': 'prod.notifiable', 'slot': 1, 'data': {'status': 'suspected', 'disease': ''}});
    expect(r.imi.sent.last['payload']['data']['status'], 'suspected');
    await tapKey(t, 'pdisease-Brucellosis');
    expect(r.last(), {'item_key': 'prod.notifiable', 'slot': 1, 'data': {'status': 'suspected', 'disease': 'Brucellosis'}});
    expect(find.byKey(const Key('pnotif-none')), findsNothing, reason: 'a raised alert stays raised');
    expect(find.byKey(const Key('notif-alert')), findsOneWidget);

    // A Tuberculosis carcass condemnation raises the alert by itself.
    await tapKey(t, 'psec-counts');
    await typeAndLeave(t, 'head-Cattle', '5');
    await pick(t, 'carc-cond', 'tuber', 'Tuberculosis');
    await typeOnly(t, 'carc-n', '1');
    await tapKey(t, 'carc-add');
    expect(find.textContaining('Suspected Tuberculosis (Condemnation: Cattle, carcasses)'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('"Production complete" lists the open items first and sends nothing; complete: prod.complete, the day shows Done',
      (t) async {
    phone(t);
    final (r, rid) = await today();
    await openProduction(t, r, rid);
    await tapKey(t, 'prod-done');
    expect(find.byKey(const Key('issues')), findsOneWidget);
    expect(find.textContaining('Nothing recorded yet: enter the slaughter count for at least one line.'), findsOneWidget);
    expect(r.prodSent(), isEmpty);

    await typeAndLeave(t, 'head-Cattle', '12');
    expect(find.text('• Cattle line: answer the post-mortem question.'), findsOneWidget, reason: 'the list follows what is typed');
    await tapKey(t, 'pm-done-yes');
    expect(find.byKey(const Key('issues')), findsNothing);
    await tapKey(t, 'prod-done');
    expect(r.last(), {'item_key': 'prod.complete', 'slot': 1, 'data': {'done': true}});
    // back on the day: Production is Done
    expect(find.byKey(const Key('part-production')), findsOneWidget);
    expect(find.textContaining('Completed', findRichText: true), findsWidgets);
    final day = await r.imi.day(rid);
    expect((day.data['prod'] as Map)['prod.complete#1'], {'done': true});

    // Undo "Production complete" (data null).
    await tapKey(t, 'part-production');
    await tapKey(t, 'prod-undo');
    expect(r.last(), {'item_key': 'prod.complete', 'slot': 1, 'data': null});
    expect(t.takeException(), isNull);
  });

  testWidgets('day screen part state: Not started, In progress, Done; Locked while may NOT stands', (t) async {
    phone(t);
    final (r, rid) = await today();
    await openDay(t, r, rid);
    expect(find.text('Not started'), findsWidgets);
    await r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 4});
    await r.imi.syncNow();
    await settle(t);
    expect(find.text('In progress'), findsOneWidget);
    await r.imi.setProduction(rid, 'prod.complete', 1, {'done': true});
    await r.imi.syncNow();
    await settle(t);
    expect(find.byKey(const Key('part-production-extra')), findsOneWidget);
    expect(find.textContaining('Completed'), findsOneWidget);

    await r.imi.decide(rid, may: false, reasons: 'Facility not clean');
    await r.imi.syncNow();
    await settle(t);
    expect(find.text('Locked'), findsOneWidget);
    expect(find.text('Locked: slaughter may NOT commence. Resolve the problem first.'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets("may NOT: the instruction, capture switched off and refused by the services; the vet's decision still goes in (R30)",
      (t) async {
    phone(t);
    final (r, rid) = await today();
    // A carcass detained before the decision.
    await r.imi.setProduction(rid, 'prod.detained', 1, {'carcass_no': '7', 'species': 'Cattle', 'reason': 'Abscess'});
    await r.imi.decide(rid, may: false, reasons: 'Facility not clean');
    await openProduction(t, r, rid);
    expect(find.byKey(const Key('prod-instruction')), findsOneWidget);
    expect(find.text('Reasons: Facility not clean'), findsOneWidget);
    expect(find.byKey(const Key('instr-resolve')), findsOneWidget);
    expect(find.text('Slaughter has started anyway? Raise a Critical non-conformance.'), findsOneWidget);
    final head = t.widget<TextField>(find.byKey(const Key('head-Cattle')));
    expect(head.enabled, isFalse);
    expect(enabled(t, 'prod-done'), isFalse);
    expect(enabled(t, 'no-carc'), isFalse);

    final n = r.imi.sent.length;
    await expectLater(r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 1}),
        throwsA(isA<Exception>().having((e) => e.toString(), 'text', contains('Slaughter may NOT commence'))));
    expect(r.imi.sent.length, n, reason: 'nothing queued under the instruction');

    await tapKey(t, 'psec-det');
    expect(enabled(t, 'det-add'), isFalse);
    await tapKey(t, 'detdec-1-condemned');
    await tapKey(t, 'detvet-1-p-4');
    await tapKey(t, 'det-paper-1-no');
    await tapKey(t, 'det-record-1');
    expect(r.prodSent().last['type'], 'vet.marked');
    expect(r.prodSent().last['vet_id'], 'p-4');
    expect(r.prodSent().last['paper_signed'], false);
    expect(t.takeException(), isNull);
  });

  testWidgets('closed day: Production read-only and refused; no definition on the device: said plainly', (t) async {
    phone(t);
    var (r, rid) = await today();
    await r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 4});
    await r.imi.closeDaySigned(rid, signaturePng: 'x');
    await openProduction(t, r, rid);
    expect(find.text('This day is submitted. Shown read-only.'), findsOneWidget);
    expect(t.widget<TextField>(find.byKey(const Key('head-Cattle'))).enabled, isFalse);
    await expectLater(r.imi.setProduction(rid, 'prod.count', 101, null), throwsA(isA<Exception>()));

    (r, rid) = await today();
    r.imi.noProductionDefinition = true;
    await openProduction(t, r, rid);
    expect(find.byKey(const Key('prod-no-definition')), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('end of day: the production totals (lines, species, units, samples and flags, detained)', (t) async {
    phone(t);
    final (r, rid) = await today();
    final f = r.imi;
    await f.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
    await f.setProduction(rid, 'prod.count', 204, {'line': 2, 'species': 'Sheep', 'head': 60});
    await f.setProduction(rid, 'prod.carcass_condemnation', 1, {'line': 1, 'species': 'Cattle', 'condition': 'Abscessation', 'number': 1});
    await f.setProduction(rid, 'prod.carcass_condemnation', 2, {'line': 2, 'species': 'Sheep', 'none': true});
    await f.setProduction(rid, 'prod.stun_to_bleed', 1, {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'});
    await f.setProduction(rid, 'prod.bleeding', 1, {'species': 'Cattle', 'value': 9, 'unit': 'minutes'});
    await f.setProduction(rid, 'prod.detained', 1, {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Liver'});
    await openDay(t, r, rid);
    await tapKey(t, 'part-eod');
    expect(find.text('In progress: "Production complete" not recorded yet'), findsOneWidget);
    expect(find.text('12 head = 12 units · carcasses 1 · offal 0'), findsOneWidget);
    expect(find.text('60 head = 10 units · No carcasses condemned today (confirmed) · offal 0'), findsOneWidget);
    expect(find.text('12 head = 12 units · carcasses condemned 1 · offal condemned 0'), findsOneWidget);
    expect(find.text('22 units (this abattoir, today)'), findsOneWidget);
    expect(find.text('1 sample, 1 over the limit'), findsOneWidget);
    expect(find.text('1 sample, 0 flagged'), findsOneWidget);
    expect(find.text('1 in all, 1 still waiting for the vet'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
