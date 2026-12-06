// The Alpha tester's path of 27 Nov 2026, all the way to "Slaughter MAY commence", driven through the screens as an inspector would:
// hand-wash basins below 40 °C -> may NOT -> Critical NC on the hand-wash water -> review the NCs -> fix the readings -> write the
// lot's action taken -> record the resolution -> MAY records. On RealishFake (the real services' derived keys). INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:material_ui/material_ui.dart';

import 'agent_helpers.dart';

const pathSizes = [
  Size2('390x844', Size(390, 844)),
  Size2('360x640 text1.3', Size(360, 640), scale: 1.3),
  Size2('1280x800 dark', Size(1280, 800), dark: true),
];

void main() {
  for (final k in pathSizes) {
    testWidgets('tester path to MAY at $k', (t) async {
      setSize(t, k);
      final r = ARig();
      final rid = await openToday(r);
      await put(r.imi, rid, morningExceptHwAndLot(2));
      await r.imi.setAnswer(rid, 'am.lot#1', problemLot());
      await pumpApp(t, r, DayScreen(recordId: rid));
      clean(t, 'day');
      await tapKey(t, 'part-morning');
      clean(t, 'morning');

      // 1. Hand-wash basins: five readings, all below 40 °C.
      await tapKey(t, 'sec-Hand-wash basins');
      for (var s = 1; s <= 5; s++) {
        await typeAndLeave(t, 'pre.hw#$s-no', 'H$s');
        await typeAndLeave(t, 'pre.hw#$s-t', '25.9');
      }
      clean(t, 'hand-wash typed');
      final vals = (await r.imi.day(rid)).data['values'] as Map;
      for (var s = 1; s <= 5; s++) {
        expect(vals['pre.hw#$s'], {'number': 'H$s', 'value': '25.9'}, reason: 'reading $s saved');
      }
      expect(find.textContaining('Below the limit: 25,9'), findsNWidgets(5));

      // 2. The decision: not in order (the basins), and MAY needs the lot's action taken.
      await tapKey(t, 'sec-Decision');
      clean(t, 'decision 1');
      expect(find.byKey(const Key('not-in-order')), findsOneWidget);
      expect(find.byKey(const Key('may-needs')), findsOneWidget);
      expect(find.textContaining('Write the action taken'), findsWidgets, reason: 'MAY needs the action taken for Lot 1');
      expect(enabled(t, find.byKey(const Key('dec-may'))), isFalse);

      // 3. may NOT with reasons.
      await tapKey(t, 'dec-not');
      await typeAndLeave(t, 'dec-reasons', 'Hand-wash basins below 40 °C');
      await tapKey(t, 'dec-record');
      clean(t, 'may NOT recorded');
      var d = await r.imi.day(rid);
      expect((d.data['decisions'] as List).last['verdict'], 'not');
      expect(find.byKey(const Key('may-needs-resolution')), findsOneWidget);
      expect(find.text('Resolved: what was fixed?'), findsOneWidget);

      // 4. A Critical NC on the hand-wash water, from the Morning's top bar; it is listed for review afterwards.
      await tapKey(t, 'raise-nc');
      await settle(t);
      clean(t, 'nc sheet');
      await tapKey(t, 'sev-Critical');
      await tapKey(t, 'area-Slaughter floor');
      await tapKey(t, 'cat-Temperature');
      await typeAndLeave(t, 'nc-desc', 'Water temperature at hand-wash basins below 40 °C');
      await typeAndLeave(t, 'nc-imm', 'Boiler restarted; basins re-checked');
      await tapKey(t, 'nc-save');
      await settle(t);
      clean(t, 'nc saved');
      expect(find.byKey(const Key('nc-save')), findsNothing);
      expect(find.text('Non-conformances raised today (1)'), findsOneWidget);
      expect(find.text('Slaughter floor: Water temperature at hand-wash basins below 40 °C'), findsOneWidget);
      expect(find.text('Critical'), findsWidgets);

      // 5. Fix the readings.
      await tapKey(t, 'sec-Hand-wash basins');
      for (var s = 1; s <= 5; s++) {
        await typeAndLeave(t, 'pre.hw#$s-t', '45');
      }
      clean(t, 'readings fixed');
      expect(find.textContaining('Below the limit'), findsNothing);

      // 6. The decision now: out of date, nothing not in order, MAY still needs the lot's action and the resolution.
      await tapKey(t, 'sec-Decision');
      clean(t, 'decision 2');
      expect(find.byKey(const Key('not-in-order')), findsNothing);
      expect(find.textContaining('Out of date'), findsWidgets, reason: 'the may NOT was taken on other answers');
      expect(find.textContaining('Write the action taken'), findsWidgets);
      expect(find.byKey(const Key('may-needs-resolution')), findsOneWidget);

      // 7. Ante-mortem: the lot's action taken.
      await tapKey(t, 'sec-Ante-mortem');
      await typeAndLeave(t, 'lot-action-1', 'Two DOA carcasses removed and condemned; vet informed');
      clean(t, 'action typed');
      d = await r.imi.day(rid);
      expect(((d.data['values'] as Map)['am.lot#1'] as Map)['action'], 'Two DOA carcasses removed and condemned; vet informed');

      // 8. The decision: only the resolution is left.
      await tapKey(t, 'sec-Decision');
      expect(find.textContaining('Write the action taken'), findsNothing);
      expect(find.byKey(const Key('may-needs-resolution')), findsOneWidget);
      expect(enabled(t, find.byKey(const Key('dec-may'))), isTrue, reason: 'everything answered: MAY can be picked');
      final res = find.widgetWithText(TextField, 'What was resolved');
      await t.ensureVisible(res);
      await t.tap(res);
      await t.enterText(res, 'Boiler restarted; all five basins now 45 °C');
      await settle(t, 3);
      await tapText(t, 'Record: resolved');
      clean(t, 'resolved');
      d = await r.imi.day(rid);
      expect((d.data['decisions'] as List).last['resolution'], isNotNull);
      expect(find.byKey(const Key('may-needs')), findsNothing, reason: 'nothing left: the box goes');
      expect(find.text('Resolved: what was fixed?'), findsNothing);

      // 9. MAY records (no reasons needed: nothing is out of order now).
      await tapKey(t, 'dec-may');
      expect(enabled(t, find.byKey(const Key('dec-record'))), isTrue);
      await tapKey(t, 'dec-record');
      clean(t, 'MAY recorded');
      d = await r.imi.day(rid);
      expect((d.data['decisions'] as List).last['verdict'], 'may');
      expect(find.textContaining('Slaughter MAY commence ('), findsOneWidget);

      // 10. The day: Morning done, Production open.
      popTop(t);
      await settle(t);
      expect(find.byKey(const Key('part-production-extra')), findsNothing, reason: 'not locked any more');
      expect(find.text('Done'), findsWidgets);
      clean(t, 'day after');
    });
  }
}
