// LIVE: ONE realistic working day of an inspector, driven through the app's real data layer (ImiServicesImpl + lib/rules) against the
// test site, the way the office website should then show it. Skipped unless LIVE=1. Invented practice data only.
//
//   DINA_PW=<from the private logins file> LIVE=1 flutter test test/e2e/live_demo_day_test.dart -r expanded
//
// The day: Dina Inspector signs in, opens today's day at PR-CHARLIE ("Shift 1"; "Shift 2" only if Shift 1 of today is already closed),
// answers every Morning item validly with believable values, records "Slaughter MAY commence", raises ONE Minor non-conformance in the
// lairage, and closes the Morning with a finger signature (a real PNG). Every message must be accepted by FSA exactly once.
//
// Data hygiene: run it at most ONCE per day (it creates a real day record and a real CAR). Nothing else is touched: no other abattoir, no
// other shift, no extra records. The password is read from DINA_PW and never printed.
//
// A check that does not decide whether the day can go on (a wording, a count) is collected and asserted at the end (step 7), so a small
// difference never leaves a half-finished day on the shared site. A refusal, or a state the next step needs, stops the day at once.
//
// Optional, for a person (or a browser script) watching the office website while it runs:
//   DEMO_STEP_FILE  each finished step is appended here as one JSON line (step, when it was done, when FSA accepted it, record, CAR number)
//   DEMO_SEEN_FILE  after each step the test waits (at most DEMO_WAIT_S seconds, default 75) until a line {"step": <step>, "who": ...}
//                   for every name in DEMO_WATCHERS (comma separated) is in this file, so each state can be seen on the website.
@Timeout(Duration(minutes: 20))
library;

import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as rules;
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/store.dart';

import 'helpers.dart';

const login = 'dina';
final password = Platform.environment['DINA_PW'] ?? '';

final live = Platform.environment['LIVE'] == '1';
final Object skip = !live ? 'set LIVE=1 to run against the test site' : (password.isEmpty ? 'set DINA_PW (never printed)' : false);

const abattoirCode = 'PR-CHARLIE';
const rulesImpl = rules.MorningRulesImpl();

// The non-conformance a real inspector would write after walking the lairage before the shift.
const ncLevel = 'Minor';
const ncArea = 'Lairage';
const ncCategory = 'Hygiene';
const ncDescription = 'Water trough in pen 3 dirty at the start of the shift.';
const ncImmediate = 'Lairage staff asked to empty, clean and refill the trough before animals are moved into pen 3.';

final stepFile = Platform.environment['DEMO_STEP_FILE'];
final seenFile = Platform.environment['DEMO_SEEN_FILE'];
final watchers = (Platform.environment['DEMO_WATCHERS'] ?? '').split(',').map((s) => s.trim()).where((s) => s.isNotEmpty).toList();
final waitSeconds = int.tryParse(Platform.environment['DEMO_WAIT_S'] ?? '') ?? 75;

final baseOverride = Platform.environment['IMI_BASE_URL'];

late TestTransport net;
late MemoryKvStore store;
late ImiServicesImpl imi;
late AbattoirRef charlie;
late String shift;
late String rid;
final today = saDate(DateTime.now());
final Map<String, String> sentBy = {}; // message id -> the step that queued it
final List<String> softFails = []; // checks that did not stop the day; asserted in step 7
String? carNumber;
var stopped = false; // an earlier step failed: the day is not continued blindly

// ignore: avoid_print
void say(String s) => print('[demo day] $s');

void soft(bool ok, String what) {
  if (ok) return;
  softFails.add(what);
  say('CHECK FAILED (noted, the day goes on): $what');
}

int nowMs() => DateTime.now().millisecondsSinceEpoch;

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

/// Sync until nothing waits (the background syncs started by every save may still be running).
Future<void> syncAll() async {
  for (var i = 0; i < 8; i++) {
    await imi.syncNow();
    if (await pending() == 0) return;
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
}

Future<void> expectNothingRefused(String what) async {
  final na = await imi.notAccepted();
  expect(na, isEmpty, reason: 'refused ($what): ${na.map((n) => '${(n['message'] as Map)['type']}=${n['reason_code']}').join(', ')}');
}

/// The messages the phone sent since sync call [before]; each must be sent once and accepted once, not as a duplicate (noted here,
/// asserted for the whole day in step 7).
List<String> sentSince(int before, String what) {
  final ids = <String>[];
  for (final s in net.syncs.skip(before)) {
    for (final m in s.messages) {
      final id = m['message_id'] as String;
      if (!ids.contains(id)) ids.add(id);
      sentBy.putIfAbsent(id, () => what);
    }
  }
  expect(ids, isNotEmpty, reason: '$what: nothing was sent to FSA');
  for (final id in ids) {
    final sends = net.syncs.where((s) => s.messages.any((m) => m['message_id'] == id)).length;
    final rs = net.resultsFor(id);
    soft(sends == 1, '$what: message $id was sent $sends times');
    soft(rs.length == 1, '$what: message $id answered ${rs.length} times');
    expect(rs.where((r) => r['outcome'] == 'accepted'), isNotEmpty, reason: '$what: $id not accepted: $rs');
    soft(rs.every((r) => r['duplicate'] == false), '$what: $id came back as a duplicate');
  }
  return ids;
}

/// Tell the watcher this step is done, then wait (bounded) until every watcher has seen it on the website.
Future<void> mark(String step, int actionAt, int acceptedAt, Map<String, dynamic> extra) async {
  final line = {'step': step, 'action_at': actionAt, 'accepted_at': acceptedAt, 'record_id': rid, 'shift': shift, ...extra};
  say('$step: accepted by FSA ${((acceptedAt - actionAt) / 1000).toStringAsFixed(1)} s after the action');
  if (stepFile == null) return;
  File(stepFile!).writeAsStringSync('${jsonEncode(line)}\n', mode: FileMode.append, flush: true);
  if (seenFile == null || watchers.isEmpty) return;
  final end = DateTime.now().add(Duration(seconds: waitSeconds));
  var missing = watchers.toList();
  while (DateTime.now().isBefore(end)) {
    final f = File(seenFile!);
    final seen = <String>{};
    for (final l in f.existsSync() ? f.readAsLinesSync() : const <String>[]) {
      try {
        final j = jsonDecode(l) as Map;
        if (j['step'] == step) seen.add(j['who'].toString());
      } catch (_) {}
    }
    missing = watchers.where((w) => !seen.contains(w)).toList();
    if (missing.isEmpty) {
      say('$step: seen on the website by ${watchers.join(', ')} (${((nowMs() - acceptedAt) / 1000).toStringAsFixed(1)} s after FSA accepted it)');
      return;
    }
    await Future<void>.delayed(const Duration(milliseconds: 250));
  }
  say('$step: NOT seen on the website by ${missing.join(', ')} within $waitSeconds s; the day goes on');
}

/// Valid answers (the shared helper, as the screens would give them), made believable: readings a little above or below their limits as
/// a real thermometer gives them, and the lot as the lairage sheet names it.
Map<String, Map<String, dynamic>> believableAnswers(Map form, int chillers, Map? settings) {
  final base = validMorningAnswers(form, chillers, settings);
  final items = {for (final it in ((form['items'] as List?) ?? const []).whereType<Map>()) it['item_key'].toString(): it};
  const above = [2.5, 3.2, 2.8, 3.6, 2.9, 3.3]; // min limits: sterilisers 84.5, 85.2 ...; hand-wash 42.5, 43.2 ...
  const below = [3.6, 3.1, 3.4, 2.8, 3.3, 3.0]; // max limits: chillers (Fresh, 7) 3.4, 3.9 ...
  final out = <String, Map<String, dynamic>>{};
  for (final e in base.entries) {
    final hash = e.key.lastIndexOf('#');
    final key = e.key.substring(0, hash);
    final slot = int.parse(e.key.substring(hash + 1));
    final it = items[key];
    var v = Map<String, dynamic>.from(e.value);
    if (it != null && it['kind'] == 'reading' && v['value'] != null && (it['direction'] == 'min' || it['direction'] == 'max')) {
      final min = it['direction'] == 'min';
      final limit = num.parse(v['value'].toString()) + (min ? -3 : 3); // the helper gives the limit +3 (min) or -3 (max)
      final raw = min ? limit + above[(slot - 1) % 6] : limit - below[(slot - 1) % 6];
      final (canon, err) = rules.parseReading(raw.toStringAsFixed(1));
      if (err == null && canon != null) v = {...v, 'value': canon};
    } else if (it != null && it['kind'] == 'lot') {
      v = {...v, 'lot': 'Lot 1', 'insp': '18', 'doa': '0', 'dip': '0', 'em': '0', 'fit': '18'};
    }
    out[e.key] = v;
  }
  return out;
}

/// One step of the day: a failure stops the steps after it (nothing is sent blindly after a problem).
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
    final reused = net.results.where((r) => r['reason_code'] == 'message_id_reused').toList();
    say('sync calls: ${net.syncs.length}; messages sent: ${sentBy.length}; results: ${net.results.length}; '
        'message_id_reused: ${reused.length}');
    if (imi.session != null) await imi.signOut(); // the pass is revoked on the server, as when the inspector signs out
    await imi.dispose();
    expect(reused, isEmpty, reason: 'message_id_reused seen');
  });

  dayStep('1. Dina signs in; her abattoir PR-CHARLIE and the Morning form are on the phone; the shift is chosen', () async {
    final s = await imi.signIn(login, password);
    expect(s.roles, contains('inspector'));
    soft(s.displayName == 'Dina Inspector', 'display name "${s.displayName}"');
    final abs = await imi.abattoirs();
    charlie = abs.firstWhere((a) => a.code == abattoirCode, orElse: () => throw StateError('$abattoirCode is not among Dina\'s abattoirs'));
    final form = await imi.currentForm(charlie.id);
    expect(form, isNotNull);
    expect(form!['form_code'], 'RM-MORNING');
    // Shift 1, unless someone already closed today's Shift 1 at Charlie (then Shift 2). An OPEN Shift 1 is someone else's day: stop.
    shift = Platform.environment['DEMO_SHIFT'] ?? 'Shift 1';
    final r1 = await imi.api.recordState(await token(), recordId(charlie.id, today, shift));
    if (r1.status == 200) {
      if (r1.map['closed'] == true && shift == 'Shift 1') {
        say('PR-CHARLIE Shift 1 of $today is already closed: this day is done on "Shift 2"');
        shift = 'Shift 2';
        final r2 = await imi.api.recordState(await token(), recordId(charlie.id, today, shift));
        expect(r2.status, isNot(200), reason: 'PR-CHARLIE Shift 2 of $today already exists too: not touched');
      } else {
        fail('PR-CHARLIE $shift of $today already exists (closed: ${r1.map['closed']}): someone else\'s day, not touched');
      }
    }
    rid = recordId(charlie.id, today, shift);
    say('signed in as ${s.displayName} (${s.roles.join(', ')}); $abattoirCode "${charlie.name}"; form v${form['version_no']} '
        '(${(form['items'] as List).length} items); day $today "$shift", record $rid');
    if (stepFile != null) {
      File(stepFile!).writeAsStringSync('${jsonEncode({'step': 'start', 'record_id': rid, 'shift': shift, 'date': today, 'at': nowMs()})}\n',
          mode: FileMode.append, flush: true);
    }
  });

  dayStep('2. open today\'s day at PR-CHARLIE: day.open accepted once', () async {
    final n0 = net.syncs.length;
    final t0 = nowMs();
    final d = await imi.openShift(charlie.id, today, shift);
    expect(d.recordId, rid);
    await syncAll();
    final tAcc = nowMs();
    await expectNothingRefused('day.open');
    final ids = sentSince(n0, 'open');
    soft(ids.length == 1, 'open: ${ids.length} messages, expected 1');
    final srv = await serverState();
    expect(srv['closed'], isFalse);
    soft(srv['morning_state'] == 'not_started', 'open: server morning_state ${srv['morning_state']}');
    await mark('open', t0, tAcc, {'messages': ids.length});
  });

  dayStep('3. answer every Morning item validly with believable values: all accepted once, the server says complete', () async {
    final form = (await imi.formFor(rid))!;
    final d = await imi.day(rid);
    final answers = believableAnswers(form, (d.data['chillers'] as num).toInt(), form['settings'] as Map?);
    final n0 = net.syncs.length;
    final t0 = nowMs();
    for (final e in answers.entries) {
      await imi.setAnswer(rid, e.key, e.value);
    }
    await syncAll();
    final tAcc = nowMs();
    await expectNothingRefused('answers');
    final ids = sentSince(n0, 'answers');
    soft(ids.length == answers.length, 'answers: ${ids.length} messages for ${answers.length} answers');
    final data = (await imi.day(rid)).data;
    expect(data['waiting_to_send'], isEmpty);
    final ds = rulesImpl.decisionState(form, data);
    expect(ds['mayEnabled'], isTrue, reason: 'still missing: ${ds['still_missing']}');
    expect(ds['fails'], isEmpty, reason: 'valid answers must not fail: ${ds['fails']}');
    final srv = await serverState();
    expect(srv['complete'], isTrue, reason: 'server missing ${srv['missing']} ${srv['am_missing']}');
    expect(data['facts_hash'], srv['facts_hash'], reason: 'the phone\'s fingerprint must equal the server\'s');
    soft((srv['values'] as Map).length == answers.length, 'answers: server holds ${(srv['values'] as Map).length} values');
    for (final e in answers.entries) {
      final got = (srv['values'] as Map)[e.key];
      if (got is! Map) {
        soft(false, 'answers: ${e.key} not on the server');
        continue;
      }
      for (final f in e.value.entries) {
        if (f.value == '') continue;
        soft(got[f.key]?.toString() == f.value.toString(), 'answers: ${e.key}.${f.key} sent "${f.value}", server "${got[f.key]}"');
      }
    }
    soft(srv['morning_state'] == 'in_progress', 'answers: server morning_state ${srv['morning_state']}');
    final readings = answers.entries.where((e) => e.value['value'] != null).map((e) => '${e.key}=${e.value['value']}').join(', ');
    say('answers: ${answers.length} items accepted; readings $readings');
    await mark('answers', t0, tAcc, {'messages': ids.length});
  });

  dayStep('4. record "Slaughter MAY commence": accepted once, on the server as Dina\'s decision', () async {
    final n0 = net.syncs.length;
    final t0 = nowMs();
    await imi.decide(rid, may: true, reasons: '');
    await syncAll();
    final tAcc = nowMs();
    await expectNothingRefused('MAY');
    final ids = sentSince(n0, 'may');
    soft(ids.length == 1, 'may: ${ids.length} messages, expected 1');
    final srv = await serverState();
    final dec = srv['decision'] as Map;
    expect(dec['verdict'], 'may');
    expect(dec['facts_hash'], srv['facts_hash']);
    soft(dec['decision_seq'] == 1, 'may: decision_seq ${dec['decision_seq']}');
    soft(dec['decided_by'] == 'Dina Inspector', 'may: decided_by ${dec['decided_by']}');
    soft(srv['morning_state'] == 'decided_may', 'may: server morning_state ${srv['morning_state']}');
    final data = (await imi.day(rid)).data;
    soft((data['latest_decision'] as Map?)?['verdict'] == 'may', 'may: the phone shows ${data['latest_decision']}');
    soft(data['decision_stale'] == false, 'may: the phone shows the decision as out of date');
    say('MAY recorded: decided_at ${dec['decided_at']}');
    await mark('may', t0, tAcc, {'messages': ids.length, 'decided_at': dec['decided_at'], 'decided_by': dec['decided_by']});
  });

  dayStep('5. raise ONE Minor non-conformance (Lairage, Hygiene): accepted once, a CAR number on the server', () async {
    final before = ((await serverState())['cars'] as List).length;
    soft(before == 0, 'nc: the new day already had $before CARs');
    final due = DateTime.parse(today).add(const Duration(days: 7));
    final dueOn = '${due.year}-${due.month.toString().padLeft(2, '0')}-${due.day.toString().padLeft(2, '0')}';
    final n0 = net.syncs.length;
    final t0 = nowMs();
    final m = await imi.raiseNonConformance(rid, level: ncLevel, description: ncDescription, extra: {
      'area': ncArea, 'category': ncCategory, 'immediate_action': ncImmediate, 'observed_on': today, 'due_on': dueOn,
      'recipient_type': 'abattoir',
    });
    await syncAll();
    final tAcc = nowMs();
    await expectNothingRefused('non-conformance');
    final ids = sentSince(n0, 'nc');
    soft(ids.length == 1 && ids.single == m['message_id'], 'nc: sent $ids');
    final r = net.resultsFor(m['message_id'] as String).first;
    carNumber = r['car_number'] as String?;
    expect(carNumber, isNotNull, reason: 'no CAR number in the answer: $r');
    soft(RegExp(r'^\d{6}-.+-\d{3}$').hasMatch(carNumber!), 'nc: CAR number "$carNumber"');
    final srv = await serverState();
    final cars = (srv['cars'] as List).cast<Map>();
    soft(cars.length == before + 1, 'nc: ${cars.length} CARs on the day after one raise');
    final mine = cars.where((c) => c['car_number'] == carNumber).toList();
    expect(mine, hasLength(1), reason: 'the CAR is on the server once');
    soft(mine.single['level'] == ncLevel, 'nc: level ${mine.single['level']}');
    soft(mine.single['area'] == ncArea, 'nc: area ${mine.single['area']}');
    soft(mine.single['description'] == ncDescription, 'nc: description "${mine.single['description']}"');
    soft((srv['open_holds'] as List).isEmpty, 'nc: a Minor made a hold');
    soft(srv['morning_state'] == 'decided_may', 'nc: morning_state ${srv['morning_state']} after a Minor');
    say('CAR $carNumber raised: $ncLevel, $ncArea, $ncCategory, due $dueOn');
    await mark('nc', t0, tAcc, {'messages': ids.length, 'car_number': carNumber, 'level': ncLevel, 'area': ncArea, 'category': ncCategory,
        'description': ncDescription, 'due_on': dueOn});
  });

  dayStep('6. close the Morning with the finger signature (a real PNG): accepted once, the server says closed', () async {
    final n0 = net.syncs.length;
    final t0 = nowMs();
    await imi.closeDaySigned(rid, signaturePng: signaturePngDataUrl());
    await syncAll();
    final tAcc = nowMs();
    await expectNothingRefused('close');
    final ids = sentSince(n0, 'close');
    soft(ids.length == 1, 'close: ${ids.length} messages, expected 1');
    final data = (await imi.day(rid)).data;
    soft(data['closed'] != null, 'close: the phone does not show the day closed');
    final srv = await serverState();
    expect(srv['closed'], isTrue);
    soft(srv['closed_at'] != null, 'close: no closed_at');
    say('Morning closed at ${srv['closed_at']}');
    await mark('close', t0, tAcc, {'messages': ids.length, 'closed_at': srv['closed_at']});
  });

  dayStep('7. the whole day: every message accepted by FSA exactly once; nothing waits or was refused; every check held', () async {
    expect(await pending(), 0, reason: 'nothing may still wait on the phone');
    await expectNothingRefused('end of the day');
    final all = <String>{for (final s in net.syncs) for (final m in s.messages) m['message_id'] as String};
    expect(all.length, sentBy.length);
    for (final id in all) {
      expect(net.syncs.where((s) => s.messages.any((m) => m['message_id'] == id)).length, 1, reason: '$id sent more than once');
      final rs = net.resultsFor(id);
      expect(rs, hasLength(1), reason: '$id answered ${rs.length} times');
      expect(rs.single['outcome'], 'accepted');
      expect(rs.single['duplicate'], isFalse);
    }
    final seqs = [for (final id in all) net.resultsFor(id).single['chain_seq']].whereType<int>().toList()..sort();
    expect(seqs.toSet().length, seqs.length, reason: 'every accepted answer has its own ledger line');
    final srv = await serverState();
    expect(srv['closed'], isTrue);
    expect((srv['cars'] as List), hasLength(1));
    expect((srv['decision'] as Map)['decision_seq'], 1, reason: 'one decision only');
    final byStep = <String, int>{};
    for (final s in sentBy.values) {
      byStep[s] = (byStep[s] ?? 0) + 1;
    }
    say('accepted once each: ${all.length} messages $byStep; answer ledger lines ${seqs.first}..${seqs.last}; '
        'server last_chain_seq ${srv['last_chain_seq']}; CAR $carNumber; record $rid');
    expect(softFails, isEmpty, reason: 'checks that failed during the day: ${softFails.join(' | ')}');
  });
}
