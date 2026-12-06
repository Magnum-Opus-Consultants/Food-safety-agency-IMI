// Bugs the agent found. Each test asserts what SHOULD happen, so it FAILS while the bug is there. INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:material_ui/material_ui.dart';

import 'agent_helpers.dart';

const phone = Size2('390x844', Size(390, 844));

Future<void> openNcFsaStaff(WidgetTester t, ARig r, String rid) async {
  await pumpApp(t, r, DayScreen(recordId: rid));
  await tapKey(t, 'raise-nc');
  await settle(t);
  await tapKey(t, 'rtype-fsa_staff');
}

/// As the real cars(): the server's CARs of this day, then the CARs of EARLIER days still to follow up (follow_up: true);
/// [received] = how many of this day's NCs FSA has received so far (null = all).
class FollowUpFake extends RealishFake {
  int? received;
  @override
  Future<List<Map<String, dynamic>>> cars(String recordId) async {
    final own = await super.cars(recordId);
    return [
      ...own.take(received ?? own.length),
      {'car_number': '261120-PRALPH-MA-004', 'level': 'Major', 'area': 'Chiller', 'description': 'Chiller 2 door seal torn (20 Nov)',
        'status_text': 'Issued, reply due', 'follow_up': true},
    ];
  }
}

class FollowUpRig extends ARig {
  final _followUp = FollowUpFake();
  @override
  FollowUpFake get imi => _followUp;
}

void main() {
  testWidgets('BUG: an earlier day\'s CAR (follow-up) is listed and counted as one of today\'s, and shows in today\'s End-of-day summary',
      (t) async {
    setSize(t, phone);
    final r = FollowUpRig();
    final rid = await openToday(r);
    await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Pen gate latch broken', extra: {'area': 'Lairage'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    final seen = <String>[];
    final label = (t.widget<Text>(find.textContaining("Today's CARs (")).data ?? '');
    if (label != "Today's CARs (1)") seen.add('Day button: "$label" (one NC raised today)');
    await tapKey(t, 'cars-open');
    final car = find.textContaining('Chiller 2 door seal torn (20 Nov)');
    if (car.evaluate().isNotEmpty && find.textContaining('20 Nov').evaluate().isNotEmpty &&
        find.textContaining('follow').evaluate().isEmpty && find.textContaining('earlier').evaluate().isEmpty) {
      seen.add("CARs screen titled \"Today's CARs\" lists the 20 Nov CAR with no mark that it is an earlier day's");
    }
    popTop(t);
    await settle(t);
    await tapKey(t, 'part-eod');
    if (find.textContaining('Chiller 2 door seal torn (20 Nov)').evaluate().isNotEmpty) {
      seen.add("End-of-day summary of today lists the 20 Nov CAR under Non-conformances");
    }
    if (find.textContaining('Pen gate latch broken').evaluate().isEmpty) seen.add('End-of-day summary misses today\'s NC');
    expect(seen, isEmpty, reason: seen.join('\n'));
  });

  testWidgets('BUG: End-of-day summary drops an NC raised after the last sync once FSA has any CAR of the day', (t) async {
    setSize(t, phone);
    final r = FollowUpRig();
    r.imi.received = 1; // FSA has the first NC; the second was raised with no signal
    final rid = await openToday(r);
    await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Pen gate latch broken', extra: {'area': 'Lairage'});
    await r.imi.raiseNonConformance(rid, level: 'Critical', description: 'Hand-wash water below 40', extra: {'area': 'Slaughter floor', 'immediate_action': 'x'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    expect(find.textContaining('Hand-wash water below 40'), findsOneWidget, reason: 'the Critical raised today is missing from the summary');
  });

  // ------------------------------------------------------------------ 1
  testWidgets('BUG: the FSA-staff picker offers people of the inspector\'s OTHER abattoirs (web phone: only this day\'s abattoir)',
      (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r); // PR-ALPHA
    await openNcFsaStaff(t, r, rid);
    expect(find.text('FSA staff member of this abattoir'), findsOneWidget);
    await t.tap(find.byKey(const Key('nc-staff-pick')));
    await settle(t);
    // Sam Vet is at PR-ALPHA; Thandi is at PR-BRAVO and Pieter at PR-CHARLIE (FakeServices.fsaStaff abattoir_id).
    expect(find.textContaining('Sam Vet'), findsWidgets);
    expect(find.textContaining('Thandi Inspector'), findsNothing, reason: 'PR-BRAVO staff offered on a PR-ALPHA day');
    expect(find.textContaining('Pieter Inspector'), findsNothing, reason: 'PR-CHARLIE staff offered on a PR-ALPHA day');
  });

  // ------------------------------------------------------------------ 2
  testWidgets('BUG: a vet on the list of two of the inspector\'s abattoirs is listed twice; picking him throws (debug build)',
      (t) async {
    setSize(t, phone);
    final r = ARig();
    r.imi.extraStaff = [
      {'person_id': 'p-1', 'display_name': 'Sam Vet (invented)', 'role': 'veterinarian', 'abattoir_id': FakeServices.abattoirList[1].id},
    ];
    final rid = await openToday(r);
    await openNcFsaStaff(t, r, rid);
    await t.tap(find.byKey(const Key('nc-staff-pick')));
    await settle(t);
    final lines = find.textContaining('Sam Vet').evaluate().length;
    await t.tap(find.textContaining('Sam Vet').last);
    await settle(t);
    final errors = allExceptions(t);
    expect(errors, isEmpty, reason: 'picking the vet listed twice throws: $errors');
    expect(lines, 1, reason: 'one person, one line (found $lines)');
  });

  // ------------------------------------------------------------------ 3
  testWidgets('BUG: no signal yet (FSA has not received the NC): the day says "Today\'s CARs (1)" but the CARs screen says "No CARs yet"',
      (t) async {
    setSize(t, phone);
    final r = ARig();
    r.imi.serverHasCars = false; // as the real services before the next sync: cars() lists only the server's CARs
    final rid = await openToday(r);
    await r.imi.raiseNonConformance(rid,
        level: 'Critical', description: 'Water at hand-wash basins below 40 °C', extra: {'area': 'Slaughter floor', 'immediate_action': 'Boiler on'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    expect(find.text("Today's CARs (1)"), findsOneWidget);
    await tapKey(t, 'cars-open');
    // What the inspector sees after tapping "Today's CARs (1)":
    expect(find.byKey(const Key('cars-empty')), findsNothing,
        reason: 'the NC raised on this phone should be listed (as "Waiting for its CAR number", as the Morning decision lists it)');
    expect(find.textContaining('Water at hand-wash basins below 40'), findsWidgets);
  });

  testWidgets('BUG: same from the Morning decision: "Open today\'s CARs" under the list of 1 opens an empty CARs screen', (t) async {
    setSize(t, phone);
    final r = ARig();
    r.imi.serverHasCars = false;
    final rid = await openToday(r);
    await r.imi.raiseNonConformance(rid, level: 'Major', description: 'Soap missing at basin 2', extra: {'area': 'Slaughter floor', 'immediate_action': 'Refilled'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Decision');
    expect(find.text('Non-conformances raised today (1)'), findsOneWidget);
    expect(find.text('Waiting for its CAR number'), findsOneWidget);
    await tapKey(t, 'raised-today-open');
    expect(find.byKey(const Key('cars-empty')), findsNothing, reason: 'the list said 1; the CARs screen shows none');
  });

  testWidgets('LOW (same as the web phone): an accidental "Add a reading" after MAY puts the decision out of date; the empty row stays',
      (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await put(r.imi, rid, morningExceptHwAndLot(2));
    for (var s = 1; s <= 5; s++) {
      await r.imi.setAnswer(rid, 'pre.hw#$s', {'number': 'H$s', 'value': '45'});
    }
    await r.imi.setAnswer(rid, 'am.lot#1', problemLot(action: 'Removed'));
    await r.imi.decide(rid, may: true);
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Sterilizers');
    await tapKey(t, 'pre.ster-add');
    expect(find.text('Sterilizer 6'), findsOneWidget);
    await tapKey(t, 'sec-Decision');
    expect(find.textContaining('Out of date'), findsNothing, reason: 'nothing was answered, yet the MAY is now out of date');
  });

  // ------------------------------------------------------------------ 5
  testWidgets('BUG (minor): closing the NC form after choosing FSA staff + a person, or a due date, closes without asking', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await openNcFsaStaff(t, r, rid);
    await t.tap(find.byKey(const Key('nc-staff-pick')));
    await settle(t);
    await t.tap(find.textContaining('Sam Vet').last);
    await settle(t);
    expect(find.text('The CAR is linked to the person picked.'), findsOneWidget);
    await tapKey(t, 'nc-close');
    expect(find.byKey(const Key('nc-discard-dialog')), findsOneWidget, reason: 'the choices entered are lost without a question');
  });
}
