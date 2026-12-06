// The heavy states (the tester's decision with everything on it, the NC sheet with the list under it, lots, short readings, the
// summary, the CARs, the update popup) at 360x640, text 1.3, 390x844, tablet and dark mode: no overflow or exception. Writes PNGs
// to look at (IMI_GOLDEN_OUT, else build/agent_shots). INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/screens/sign_in_screen.dart';
import 'package:material_ui/material_ui.dart';

import '../ui/update_prompt_test.dart' show PromptRig;
import 'agent_helpers.dart';

final rootKey = GlobalKey();

Future<void> app(WidgetTester t, ServiceBundle b, Widget home) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
  await t.pumpWidget(RepaintBoundary(key: rootKey, child: ImiApp(key: UniqueKey(), services: b, home: home)));
  await settle(t);
}

/// Records the exceptions (an overflow) with where they happened, takes a PNG, and goes on.
Future<void> look(WidgetTester t, Size2 k, String name, List<String> problems) async {
  await settle(t, 3);
  for (final e in allExceptions(t)) {
    problems.add('$name: ${e.toString().split('\n').first}');
  }
  final dir = k.label.replaceAll(' ', '_');
  await expectLater(find.byKey(rootKey), matchesGoldenFile('$dir/$name.png'));
}

const long =
    'Water temperature at all hand-wash basins on the slaughter floor below 40 °C before the start of slaughter; the boiler was off '
    'overnight and the supervisor did not check it.';

/// The tester's day at the decision, with everything the panel can show at once.
Future<(ARig, String)> heavyDay() async {
  final r = ARig();
  final rid = await openToday(r);
  await put(r.imi, rid, morningExceptHwAndLot(2));
  for (var s = 1; s <= 3; s++) {
    await r.imi.setAnswer(rid, 'pre.hw#$s', {'number': 'H$s', 'value': '25.9'});
  }
  await r.imi.setAnswer(rid, 'pre.facility#1', no); // a commence hint
  await r.imi.setAnswer(rid, 'am.lot#1', {...problemLot(), 'permits': 'no', 'procedures': 'no', 'defects': 'Two lame ewes; C-branded 114'});
  await r.imi.setAnswer(rid, 'am.lot#2', {...problemLot(), 'lot': 'Lot 2', 'species': 'Sheep', 'action': 'Penned apart'});
  await r.imi.decide(rid, may: false, reasons: 'Hand-wash basins below 40 °C; facility not clean');
  await r.imi.raiseNonConformance(rid, level: 'Critical', description: long, extra: {'area': 'Slaughter floor', 'immediate_action': 'Boiler restarted'});
  await r.imi.raiseNonConformance(rid, level: 'Major', description: 'Soap missing at basin 2', extra: {'area': 'Slaughter floor', 'immediate_action': 'Refilled'});
  await r.imi.raiseNonConformance(rid, level: 'Minor', description: 'Pen gate latch broken', extra: {'area': 'Lairage'});
  return (r, rid);
}

void main() {
  setUpAll(() async {
    goldenFileComparator = WriteOnlyComparator();
    await loadFonts();
  });

  for (final k in sizes) {
    testWidgets('heavy states at $k', (t) async {
      setSize(t, k);
      final problems = <String>[];

      // Sign in.
      await app(t, ARig().bundle, const SignInScreen());
      await look(t, k, 'signin', problems);

      // The decision with everything on it (offline: the NCs wait for their CAR numbers).
      var (r, rid) = await heavyDay();
      r.imi.serverHasCars = false;
      await app(t, r.bundle, DayScreen(recordId: rid));
      await look(t, k, 'day', problems);
      await tapKey(t, 'part-morning');
      await tapKey(t, 'sec-Decision');
      await look(t, k, 'decision_top', problems);
      for (final key in ['raised-today', 'may-needs', 'dec-may', 'dec-record', 'preview']) {
        final f = find.byKey(Key(key));
        if (f.evaluate().isEmpty) {
          problems.add('decision: no $key');
          continue;
        }
        await t.ensureVisible(f.first);
        await settle(t, 2);
        await look(t, k, 'decision_$key', problems);
      }
      final res = find.text('Record: resolved');
      expect(res, findsOneWidget);
      await t.ensureVisible(res);
      await look(t, k, 'decision_resolution', problems);
      await tapKey(t, 'dec-may');
      await look(t, k, 'decision_may_picked', problems);

      // The NC sheet with FSA staff and the list under it.
      await tapKey(t, 'raise-nc');
      await settle(t);
      await tapKey(t, 'sev-Critical');
      await tapKey(t, 'rtype-fsa_staff');
      await look(t, k, 'nc_sheet', problems);
      final list = find.byKey(const Key('raised-today'));
      await t.ensureVisible(list.last);
      await settle(t, 2);
      await look(t, k, 'nc_sheet_list', problems);
      popTop(t);
      await settle(t);

      // Ante-mortem lots and the short hand-wash readings.
      await tapKey(t, 'sec-Ante-mortem');
      await t.ensureVisible(find.byKey(const Key('lot-1')));
      await look(t, k, 'antemortem_lot1', problems);
      await t.ensureVisible(find.byKey(const Key('lot-action-1')));
      await look(t, k, 'antemortem_lot1_action', problems);
      await tapKey(t, 'sec-Hand-wash basins');
      await look(t, k, 'handwash_short', problems);
      popTop(t);
      await settle(t);

      // Production locked, end of day blocked, the CARs (offline then received).
      await tapKey(t, 'part-production');
      await look(t, k, 'production_locked', problems);
      popTop(t);
      await settle(t);
      await tapKey(t, 'part-eod');
      await look(t, k, 'eod', problems);
      popTop(t);
      await settle(t);
      await tapKey(t, 'cars-open');
      await look(t, k, 'cars_offline', problems);
      popTop(t);
      await settle(t);
      r.imi.serverHasCars = true;
      await tapKey(t, 'cars-open');
      await look(t, k, 'cars_received', problems);

      // The update popup: installs not allowed, then a failed download.
      final pr = PromptRig();
      await pr.imi.signIn('inspector', 'pw');
      pr.platform.allowed = false;
      await app(t, ServiceBundle(imi: pr.imi, pin: pr.pin, rules: const MorningRulesImpl(), fake: true, updates: pr.updates),
          const HomeScreen(freshSignIn: true));
      await look(t, k, 'update_prompt', problems);
      await tapKey(t, 'update-prompt-go');
      await look(t, k, 'update_prompt_permission', problems);
      pr.platform.allowed = true;
      await tapKey(t, 'update-prompt-go');
      await settle(t);
      await look(t, k, 'update_prompt_failed', problems);
      final go = find.byKey(const Key('update-prompt-go'));
      if (go.evaluate().isNotEmpty) {
        final rect = t.getRect(go);
        if (rect.bottom > k.size.height || rect.top < 0) problems.add('update popup: the button is off screen ($rect)');
      }

      expect(problems, isEmpty, reason: problems.join('\n'));
    });
  }
}
