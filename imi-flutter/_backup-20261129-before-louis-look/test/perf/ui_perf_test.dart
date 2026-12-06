// Performance probes of the screens (FakeServices, a LARGE Morning form, several days on the device): how many times the rules run,
// how many item widgets build, how many times the screens read the services, and the wall time in the test, per inspector action.
// The numbers are printed (`PERF ...`) and held to budgets so a later change cannot quietly make a tap rebuild everything again.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/perf_counters.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/dev_fakes.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

/// FakeServices that counts every read the screens make.
class CountingFake extends FakeServices {
  CountingFake() : super(delay: Duration.zero);
  @override
  Future<DayRecord> day(String recordId) {
    PerfCounters.bump('read.day');
    return super.day(recordId);
  }

  @override
  Future<List<DayRecord>> days() {
    PerfCounters.bump('read.days');
    return super.days();
  }

  @override
  Future<Map<String, dynamic>?> formFor(String recordId) {
    PerfCounters.bump('read.formFor');
    return super.formFor(recordId);
  }

  @override
  Future<List<Map<String, dynamic>>> notAccepted() {
    PerfCounters.bump('read.notAccepted');
    return super.notAccepted();
  }

  @override
  Future<List<Map<String, dynamic>>> cars(String recordId) {
    PerfCounters.bump('read.cars');
    return super.cars(recordId);
  }
}

/// The v2 Morning plus 40 more questions in Facility and 10 more sections of 10 questions (about 160 items).
Map<String, dynamic> bigForm() {
  final f = FakeServices.form();
  final items = [...(f['items'] as List)];
  final extra = <Map<String, dynamic>>[
    for (var i = 1; i <= 40; i++)
      {'item_key': 'pre.fx$i', 'section': 'Facility', 'label': 'Facility extra $i clean?', 'kind': 'yes_no', 'fail_value': 'no', 'required': true},
    for (var s = 1; s <= 10; s++)
      for (var i = 1; i <= 10; i++)
        {'item_key': 'pre.s${s}q$i', 'section': 'Extra section $s', 'label': 'Extra $s question $i in order?', 'kind': 'yes_no', 'fail_value': 'no', 'required': true},
  ];
  // the extra items go before the ante-mortem ones, as pre-operational items do
  final am = items.indexWhere((i) => (i as Map)['item_key'].toString().startsWith('am.'));
  items.insertAll(am, extra);
  return {...f, 'items': items};
}

class Rig {
  final imi = CountingFake();
  final pin = DevFakePinService();
  ServiceBundle get bundle => ServiceBundle(imi: imi, pin: pin, rules: const MorningRulesImpl(), fake: true);
}

Future<void> settle(WidgetTester t, [int n = 12]) async {
  for (var i = 0; i < n; i++) {
    await t.pump(const Duration(milliseconds: 60));
  }
}

Future<void> tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pump();
  await t.tap(f);
  await settle(t, 6);
}

void tablet(WidgetTester t) {
  t.view.physicalSize = const Size(2560, 1600);
  t.view.devicePixelRatio = 2.0;
  addTearDown(t.view.reset);
}

/// Signs in, opens today's day at the first abattoir and 6 earlier days at the others; returns today's record id.
Future<String> setUpDays(Rig r) async {
  r.imi.forms[FakeServices.formVersionId] = bigForm();
  await r.imi.signIn('inspector', 'pw');
  for (var d = 1; d <= 3; d++) {
    for (final a in FakeServices.abattoirList.skip(1)) {
      final rec = await r.imi.openShift(a.id, '2026-11-${(10 + d).toString().padLeft(2, '0')}', 'Shift 1');
      for (var i = 1; i <= 20; i++) {
        await r.imi.setAnswer(rec.recordId, 'pre.fx$i', 'yes');
      }
    }
  }
  final today = await r.imi.openDay(FakeServices.abattoirList.first.id, todaySa());
  await r.imi.syncNow();
  return today.recordId;
}

String fmt(Map<String, int> m) => (m.entries.toList()..sort((a, b) => a.key.compareTo(b.key))).map((e) => '${e.key}=${e.value}').join(' ');

void main() {
  testWidgets('PERF: open a day, open the Morning, tap answers, sync events (large form, 7 days on the device)', (t) async {
    tablet(t);
    final r = Rig();
    await setUpDays(r);
    final results = <String, Map<String, int>>{};
    final times = <String, int>{};

    Future<void> measure(String name, Future<void> Function() body) async {
      PerfCounters.reset();
      final sw = Stopwatch()..start();
      await body();
      sw.stop();
      results[name] = PerfCounters.snapshot();
      times[name] = sw.elapsedMilliseconds;
      debugPrint('PERF $name: ${sw.elapsedMilliseconds} ms | ${fmt(results[name]!)}');
    }

    await measure('home', () async {
      await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
      await settle(t);
    });
    expect(find.byKey(const Key('open-PR-ALPHA')), findsOneWidget);

    await measure('open day', () => tap(t, find.byKey(const Key('open-PR-ALPHA'))));
    expect(find.byKey(const Key('part-morning')), findsOneWidget);

    await measure('open morning', () => tap(t, find.byKey(const Key('part-morning'))));
    expect(find.byKey(const Key('yn-pre.facility-yes')), findsOneWidget);

    // One answer tapped on the long Facility section (43 questions).
    await measure('tap 1 answer', () => tap(t, find.byKey(const Key('yn-pre.facility-yes'))));
    await measure('tap 5 answers', () async {
      for (var i = 1; i <= 5; i++) {
        await tap(t, find.byKey(Key('yn-pre.fx$i-no')));
      }
    });

    // Background sync events with nothing new (a sync that sent nothing, a connectivity blip): 10 of them.
    await measure('10 empty sync events', () async {
      for (var i = 0; i < 10; i++) {
        await r.imi.syncNow();
        await t.pump(const Duration(milliseconds: 20));
      }
      await settle(t);
    });

    // The answers were saved and are shown (behaviour unchanged).
    final rec = await r.imi.day(r.imi.sent.last['record_id'] as String);
    expect((rec.data['values'] as Map)['pre.facility#1'], {'answer': 'yes'});
    expect((rec.data['values'] as Map)['pre.fx5#1'], {'answer': 'no'});
    expect(find.text('✓ Yes'), findsWidgets);

    debugPrint('PERF summary: ${times.entries.map((e) => '${e.key} ${e.value}ms').join(', ')}');
    PerfBudget.check(results);
  });
}

/// Budgets (filled in from the measured numbers after the optimisation; see the report). Null = not checked.
class PerfBudget {
  static const Map<String, Map<String, int>> max = {
    // before: build.item=43, rules.evaluate=8, rules.fingerprint=2, build.Home=1 per tap
    'tap 1 answer': {'build.item': 1, 'rules.evaluate': 1, 'rules.fingerprint': 1, 'build.Home': 0, 'read.days': 0},
    'tap 5 answers': {'build.item': 5, 'rules.evaluate': 5, 'build.Home': 0, 'build.DayBody': 0},
    // before: build.item=430, rules.evaluate=40, build.Home=10, build.DayBody=10
    '10 empty sync events': {'build.item': 0, 'rules.evaluate': 0, 'build.Home': 0, 'build.DayBody': 0},
  };

  static void check(Map<String, Map<String, int>> results) {
    for (final e in max.entries) {
      final got = results[e.key] ?? const {};
      for (final b in e.value.entries) {
        expect(got[b.key] ?? 0, lessThanOrEqualTo(b.value), reason: '${e.key}: ${b.key}');
      }
    }
  }
}
