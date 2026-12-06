// ONE realistic working day, part 1 (the app): the Morning of a NEW day, driven through the app's real data layer (ImiServicesImpl +
// lib/rules), so that part 2 (Production, End of day and the signed close) can be done on the inspector website and the office website
// shows ONE continuous day (Louis's linking test: "one inspector does the morning checks on the phone and the production entries on the
// website, in one day").
//
//   DAY=1 DAY_LOGIN=anna DAY_PW=<never printed> DAY_ABATTOIR=PR-ALPHA DAY_SHIFT="Shift 2" flutter test test/e2e/live_production_day_test.dart
//   (add IMI_BASE_URL=http://127.0.0.1:3515 for the preview rehearsal; any other address is refused)
//
// Data hygiene: it opens a NEW day only. If that abattoir's day and shift already exist, it stops and touches nothing (someone else's day).
// Invented practice data only. Each message must be accepted by FSA exactly once.
@Timeout(Duration(minutes: 15))
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as rules;
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/store.dart';

import 'helpers.dart';

final env = Platform.environment;
final login = env['DAY_LOGIN'] ?? '';
final password = env['DAY_PW'] ?? '';
final abattoirCode = env['DAY_ABATTOIR'] ?? '';
final shift = env['DAY_SHIFT'] ?? '';
final baseOverride = env['IMI_BASE_URL'];
const previewUrl = 'http://127.0.0.1:3515';

final Object skip = env['DAY'] != '1'
    ? 'set DAY=1 to record one real day'
    : (login.isEmpty || password.isEmpty || abattoirCode.isEmpty || shift.isEmpty)
        ? 'set DAY_LOGIN, DAY_PW, DAY_ABATTOIR and DAY_SHIFT'
        : (baseOverride != null && baseOverride != previewUrl)
            ? 'only the live site (no IMI_BASE_URL) or the preview ($previewUrl)'
            : false;

const rulesImpl = rules.MorningRulesImpl();
late TestTransport net;
late MemoryKvStore store;
late ImiServicesImpl imi;
late AbattoirRef ab;
late String rid;
final today = saDate(DateTime.now());
var stopped = false;

// ignore: avoid_print
void say(String s) => print('[app day] $s');

Future<String> token() async => ((await store.get('auth')) as Map)['token'] as String;

Future<Map<String, dynamic>> serverState() async {
  final r = await imi.api.recordState(await token(), rid);
  expect(r.status, 200, reason: 'records/$rid/state');
  return r.map;
}

Future<int> pending() async {
  final ob = (await store.get('outbox')) as Map?;
  return ob?['items'] is List ? (ob!['items'] as List).length : 0;
}

Future<void> syncAll() async {
  for (var i = 0; i < 8; i++) {
    await imi.syncNow();
    if (await pending() == 0) return;
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
}

Future<void> nothingRefused(String what) async {
  final na = await imi.notAccepted();
  expect(na, isEmpty, reason: 'refused ($what): ${na.map((n) => '${(n['message'] as Map)['type']}=${n['reason_code']}').join(', ')}');
}

void acceptedOnce(int before, String what) {
  final ids = <String>{for (final s in net.syncs.skip(before)) for (final m in s.messages) m['message_id'] as String};
  expect(ids, isNotEmpty, reason: '$what: nothing was sent');
  for (final id in ids) {
    final rs = net.resultsFor(id);
    expect(rs, hasLength(1), reason: '$what: $id answered ${rs.length} times');
    expect(rs.single['outcome'], 'accepted', reason: '$what: $id ${rs.single}');
    expect(rs.single['duplicate'], isFalse);
  }
  say('$what: ${ids.length} message(s), each accepted once');
}

/// Valid Morning answers as a real inspector gives them: readings a little inside their limits, the lot as the lairage sheet names it.
Map<String, Map<String, dynamic>> believableAnswers(Map form, int chillers, Map? settings) {
  final base = validMorningAnswers(form, chillers, settings);
  final items = {for (final it in ((form['items'] as List?) ?? const []).whereType<Map>()) it['item_key'].toString(): it};
  const above = [2.5, 3.2, 2.8, 3.6, 2.9, 3.3];
  const below = [3.6, 3.1, 3.4, 2.8, 3.3, 3.0];
  final out = <String, Map<String, dynamic>>{};
  for (final e in base.entries) {
    final hash = e.key.lastIndexOf('#');
    final key = e.key.substring(0, hash);
    final slot = int.parse(e.key.substring(hash + 1));
    final it = items[key];
    var v = Map<String, dynamic>.from(e.value);
    if (it != null && it['kind'] == 'reading' && v['value'] != null && (it['direction'] == 'min' || it['direction'] == 'max')) {
      final min = it['direction'] == 'min';
      final limit = num.parse(v['value'].toString()) + (min ? -3 : 3);
      final raw = min ? limit + above[(slot - 1) % 6] : limit - below[(slot - 1) % 6];
      final (canon, err) = rules.parseReading(raw.toStringAsFixed(1));
      if (err == null && canon != null) v = {...v, 'value': canon};
    } else if (it != null && it['kind'] == 'lot') {
      v = {...v, 'lot': 'Lot 1', 'insp': '90', 'doa': '0', 'dip': '0', 'em': '0', 'fit': '90'};
    }
    out[e.key] = v;
  }
  return out;
}

void dayStep(String name, Future<void> Function() body) {
  test(name, () async {
    if (stopped) fail('not done: an earlier step failed');
    try {
      await body();
    } catch (_) {
      stopped = true;
      rethrow;
    }
  }, skip: skip);
}

void main() {
  setUpAll(() async {
    if (skip != false) return;
    net = TestTransport();
    store = MemoryKvStore();
    imi = ImiServicesImpl(api: ApiClient(client: net, baseUrl: baseOverride), store: store, autoSync: false);
    await imi.init();
  });

  tearDownAll(() async {
    if (skip != false) return;
    if (imi.session != null) await imi.signOut();
    await imi.dispose();
  });

  dayStep('1. sign in; the abattoir and the Morning form are on the phone; the day and shift are NEW', () async {
    final s = await imi.signIn(login, password);
    expect(s.roles, contains('inspector'));
    final abs = await imi.abattoirs();
    ab = abs.firstWhere((a) => a.code == abattoirCode, orElse: () => throw StateError('$abattoirCode is not among $login\'s abattoirs'));
    final form = await imi.currentForm(ab.id);
    expect(form?['form_code'], 'RM-MORNING');
    rid = recordId(ab.id, today, shift);
    final r = await imi.api.recordState(await token(), rid);
    expect(r.status, isNot(200), reason: '$abattoirCode $today "$shift" already exists: someone else\'s day, not touched');
    say('signed in as ${s.displayName}; $abattoirCode "${ab.name}"; Morning form v${form!['version_no']}; day $today "$shift"; record $rid');
  });

  dayStep('2. open the day', () async {
    final n0 = net.syncs.length;
    final d = await imi.openShift(ab.id, today, shift);
    expect(d.recordId, rid);
    await syncAll();
    await nothingRefused('day.open');
    acceptedOnce(n0, 'open');
    expect((await serverState())['closed'], isFalse);
  });

  dayStep('3. answer every Morning item: all accepted once; the phone\'s fingerprint equals the server\'s', () async {
    final form = (await imi.formFor(rid))!;
    final d = await imi.day(rid);
    final answers = believableAnswers(form, (d.data['chillers'] as num).toInt(), form['settings'] as Map?);
    final n0 = net.syncs.length;
    for (final e in answers.entries) {
      await imi.setAnswer(rid, e.key, e.value);
    }
    await syncAll();
    await nothingRefused('answers');
    acceptedOnce(n0, 'answers');
    final data = (await imi.day(rid)).data;
    final ds = rulesImpl.decisionState(form, data);
    expect(ds['mayEnabled'], isTrue, reason: 'still missing: ${ds['still_missing']}');
    expect(ds['fails'], isEmpty);
    final srv = await serverState();
    expect(srv['complete'], isTrue, reason: 'server missing ${srv['missing']} ${srv['am_missing']}');
    expect(data['facts_hash'], srv['facts_hash']);
    say('${answers.length} Morning answers on the server');
  });

  dayStep('4. record "Slaughter MAY commence": the server holds it; Production opens', () async {
    final n0 = net.syncs.length;
    await imi.decide(rid, may: true, reasons: '');
    await syncAll();
    await nothingRefused('MAY');
    acceptedOnce(n0, 'MAY');
    final srv = await serverState();
    expect((srv['decision'] as Map)['verdict'], 'may');
    expect(srv['morning_state'], 'decided_may');
    expect(await pending(), 0);
    say('MAY recorded at ${(srv['decision'] as Map)['decided_at']}; the day is ready for Production on the website');
  });
}
