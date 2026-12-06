// Production at 360x640, text 1.3, 390x844, tablet and DARK mode (the agent_checks sizes): every tab with a full day on it, the
// pre-filled non-conformance, the vet's decision, the open items, the lock and the End of day totals; every exception (an overflow)
// is collected, and a PNG of each state is written to look at (IMI_GOLDEN_OUT, else build/agent_shots). INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/words.dart' show todaySa;
import 'package:material_ui/material_ui.dart';

import '../ui/responsive_test.dart' show fillProduction;
import 'agent_helpers.dart';

final rootKey = GlobalKey();

Future<void> app(WidgetTester t, ARig r, Widget home) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
  await t.pumpWidget(RepaintBoundary(key: rootKey, child: ImiApp(key: UniqueKey(), services: r.bundle, home: home)));
  await settle(t);
}

Future<void> look(WidgetTester t, Size2 k, String name, List<String> problems) async {
  await settle(t, 3);
  for (final e in allExceptions(t)) {
    problems.add('$name: ${e.toString().split('\n').first}');
  }
  await expectLater(find.byKey(rootKey), matchesGoldenFile('production/${k.label.replaceAll(' ', '_')}/$name.png'));
}

void main() {
  setUpAll(() async {
    goldenFileComparator = WriteOnlyComparator();
    await loadFonts();
  });

  for (final k in sizes) {
    testWidgets('production states at $k', (t) async {
      setSize(t, k);
      final problems = <String>[];
      var r = ARig();
      var rid = await openToday(r);
      await r.imi.decide(rid, may: true);
      await fillProduction(r.imi, rid);
      await app(t, r, DayScreen(recordId: rid));
      await look(t, k, 'day', problems);
      await tapKey(t, 'part-production');
      await look(t, k, 'counts', problems);
      for (final key in ['carcass', 'offal', 'pm-done', 'live']) {
        await t.ensureVisible(find.byKey(Key(key)));
        await look(t, k, 'counts_$key', problems);
      }
      await tapKey(t, 'carc-cond-all');
      await look(t, k, 'counts_conditions_all', problems);
      await tapKey(t, 'psec-sb');
      await look(t, k, 'stun_bleed', problems);
      await t.ensureVisible(find.byKey(const Key('bleed-list')));
      await look(t, k, 'stun_bleed_bleeding', problems);
      await tapKey(t, 'sb-nc-2');
      await look(t, k, 'stun_nc_prefilled', problems);
      popTop(t);
      await settle(t);
      await tapKey(t, 'psec-det');
      await look(t, k, 'detained', problems);
      await tapKey(t, 'detdec-1-partially_condemned');
      await t.ensureVisible(find.byKey(const Key('det-record-1')));
      await look(t, k, 'detained_vet_form', problems);
      await tapKey(t, 'pnotif-suspected');
      await tapKey(t, 'pdisease-Brucellosis');
      await look(t, k, 'notifiable', problems);
      await tapKey(t, 'prod-done');
      await t.ensureVisible(find.byKey(const Key('issues')));
      await look(t, k, 'open_items', problems);
      popTop(t);
      await settle(t);
      await tapKey(t, 'part-eod');
      await look(t, k, 'eod_totals', problems);

      // Medium tier (Bravo): the checks.
      r = ARig();
      await r.imi.signIn('inspector', 'pw');
      rid = (await r.imi.openDay(FakeServices.abattoirList[1].id, todaySa())).recordId;
      await r.imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 30});
      await r.imi.setProduction(rid, 'prod.scheduled_check', 101, {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84});
      await app(t, r, DayScreen(recordId: rid));
      await tapKey(t, 'part-production');
      await t.ensureVisible(find.byKey(const Key('checks')));
      await look(t, k, 'checks_medium', problems);

      // Locked.
      r = ARig();
      rid = await openToday(r);
      await r.imi.decide(rid, may: false, reasons: 'Facility not clean');
      await app(t, r, DayScreen(recordId: rid));
      await tapKey(t, 'part-production');
      await look(t, k, 'locked', problems);

      expect(problems, isEmpty, reason: problems.join('\n'));
    });
  }
}
