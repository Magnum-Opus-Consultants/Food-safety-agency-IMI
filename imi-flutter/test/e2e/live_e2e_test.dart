// LIVE end-to-end tests of the app's data layer (ImiServicesImpl + lib/rules) against the test site. Skipped unless LIVE=1:
//   LIVE=1 flutter test test/e2e
// Practice account (invented data). Data hygiene: ONLY PR-BRAVO is touched, on today's date (the server accepts day.open for today
// only: wrong_date), each scenario on its OWN shift named "E2E <scenario> <run tag>" so reruns never meet a closed day and the
// tablet testers' days (PR-ALPHA, PR-CHARLIE) are never touched.
@Timeout(Duration(minutes: 10))
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as rules;
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/store.dart';

import 'helpers.dart';

const login = 'Ethan';
final password = Platform.environment['IMI_E2E_PW'] ?? ''; // never in the source

final live = Platform.environment['LIVE'] == '1';
final skip = live ? false : 'set LIVE=1 to run against the test site';

// The run tag keeps every run's shifts apart (HHmmss, South African time).
final _sa = DateTime.now().toUtc().add(const Duration(hours: 2));
final tag = '${_sa.hour.toString().padLeft(2, '0')}${_sa.minute.toString().padLeft(2, '0')}${_sa.second.toString().padLeft(2, '0')}';
String shiftName(String s) => 'E2E $s $tag';

const rulesImpl = rules.MorningRulesImpl();

/// IMI_BASE_URL overrides the server (e.g. http://127.0.0.1:3511 through `ssh -L 3511:127.0.0.1:3511 root@<droplet>`, which
/// reaches the same Django without the nginx gate). Default: the app's own ImiConfig.baseUrl.
final baseOverride = Platform.environment['IMI_BASE_URL'];
ApiClient newApi([http.Client? c]) => ApiClient(client: c, baseUrl: baseOverride);

/// A sentence a person can read: no reason codes, no JSON, no HTTP numbers, no Dart exception names.
void expectPlain(String s, {String? why}) {
  expect(s.trim(), isNotEmpty, reason: why);
  expect(s, isNot(matches(RegExp(r'\b[a-z]+_[a-z_]+\b'))), reason: 'reason code shown to the user: "$s" ${why ?? ''}');
  expect(s, isNot(contains('{')), reason: 'JSON shown: "$s"');
  expect(s, isNot(matches(RegExp(r'\b(401|403|422|500)\b'))), reason: 'HTTP status shown: "$s"');
  expect(s, isNot(contains('Exception')), reason: 'exception shown: "$s"');
  expect(s, isNot(contains('null')), reason: '"null" shown: "$s"');
}

late TestTransport net;
late MemoryKvStore store;
late ImiServicesImpl imi;
late AbattoirRef bravo;
final today = saDate(DateTime.now());

Future<String> token(KvStore s) async => ((await s.get('auth')) as Map)['token'] as String;

Future<Map<String, dynamic>> serverState(String rid) async {
  final r = await imi.api.recordState(await token(store), rid);
  expect(r.status, 200, reason: 'records/$rid/state');
  return r.map;
}

Future<int> pending(ImiServicesImpl s) async => ((await s.store.get('outbox')) as Map?)?['items'] is List
    ? (((await s.store.get('outbox')) as Map)['items'] as List).length
    : 0;

/// Sync until nothing of this person waits (the background syncs started by every save may still be running).
Future<void> syncAll(ImiServicesImpl s) async {
  for (var i = 0; i < 6; i++) {
    await s.syncNow();
    if (await pending(s) == 0) return;
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
}

/// Answer every Morning item validly, as the screens would (form from formFor, readings through parseReading).
Future<Map<String, Map<String, dynamic>>> answerEverything(String rid) async {
  final form = await imi.formFor(rid);
  expect(form, isNotNull, reason: 'the day\'s own form is on the phone');
  final d = await imi.day(rid);
  final answers = validMorningAnswers(form!, (d.data['chillers'] as num).toInt(), form['settings'] as Map?);
  for (final e in answers.entries) {
    await imi.setAnswer(rid, e.key, e.value);
  }
  return answers;
}

Future<void> expectNothingRefused([String? what]) async {
  final na = await imi.notAccepted();
  expect(na, isEmpty, reason: 'refused ${what ?? ''}: ${na.map((n) => '${(n['message'] as Map)['type']}=${n['reason_code']}').join(', ')}');
}

Future<Map<String, dynamic>> stateAfterSync(String rid) async {
  await syncAll(imi);
  return (await imi.day(rid)).data;
}

void main() {
  late String ridMain; // scenarios 2-5 (shift "E2E main")
  late String ridStop; // scenario 6
  late String ridOff; // scenarios 7, 8, 10

  setUpAll(() async {
    if (!live) return;
    net = TestTransport();
    store = MemoryKvStore();
    imi = ImiServicesImpl(api: newApi(net), store: store, autoSync: false);
    await imi.init();
  });

  tearDownAll(() async {
    if (!live) return;
    final bad = net.results.where((r) => r['reason_code'] == 'message_id_reused').toList();
    // ignore: avoid_print
    print('sync calls: ${net.syncs.length}, results: ${net.results.length}, message_id_reused: ${bad.length}; run tag $tag');
    await imi.signOut();
    await imi.dispose();
    expect(bad, isEmpty, reason: 'message_id_reused seen');
  });

  test('1. sign in, then forms, abattoirs and the staff picklist load', () async {
    final s = await imi.signIn(login, password);
    expect(s.personId, isNotEmpty);
    expect(s.roles, contains('inspector'));
    final abs = await imi.abattoirs();
    final codes = abs.map((a) => a.code).toSet();
    expect(codes, containsAll(['PR-ALPHA', 'PR-BRAVO', 'PR-CHARLIE']));
    bravo = abs.firstWhere((a) => a.code == 'PR-BRAVO');
    final form = await imi.currentForm(bravo.id);
    expect(form, isNotNull);
    expect(form!['form_code'], 'RM-MORNING');
    expect((form['items'] as List), isNotEmpty);
    final staff = await imi.fsaStaff();
    expect(staff.every((p) => p['person_id'] != s.personId), isTrue, reason: 'the picklist never lists the signed-in person');
    expect(staff.every((p) => p['display_name'] is String && p['abattoir_id'] is String), isTrue);
    // ignore: avoid_print
    print('signed in as ${s.displayName}; ${abs.length} abattoirs; form v${form['version_no']} (${(form['items'] as List).length} items); '
        'staff picklist ${staff.length} people; run tag $tag');
  }, skip: skip);

  test('2. open a PR-BRAVO day, answer every Morning item validly, rules allow MAY, record MAY, server accepts', () async {
    final d = await imi.openShift(bravo.id, today, shiftName('main'));
    ridMain = d.recordId;
    await syncAll(imi);
    await expectNothingRefused('day.open');
    final answers = await answerEverything(ridMain);
    final data = await stateAfterSync(ridMain);
    await expectNothingRefused('answers');
    expect(data['waiting_to_send'], isEmpty);
    final form = (await imi.formFor(ridMain))!;
    final ds = rulesImpl.decisionState(form, data);
    expect(ds['mayEnabled'], isTrue, reason: 'still missing: ${ds['still_missing']}');
    expect(ds['fails'], isEmpty, reason: 'valid answers must not fail: ${ds['fails']}');
    final srv = await serverState(ridMain);
    expect(srv['complete'], isTrue, reason: 'server missing ${srv['missing']} ${srv['am_missing']}');
    expect(data['facts_hash'], srv['facts_hash'], reason: 'phone fingerprint must equal the server\'s');
    expect(ds['fingerprint'], srv['facts_hash']);
    expect((srv['values'] as Map).length, answers.length);

    await imi.decide(ridMain, may: true, reasons: '');
    final after = await stateAfterSync(ridMain);
    await expectNothingRefused('MAY');
    final srv2 = await serverState(ridMain);
    expect((srv2['decision'] as Map)['verdict'], 'may');
    expect((srv2['decision'] as Map)['facts_hash'], srv['facts_hash']);
    expect(srv2['morning_state'], 'decided_may');
    expect((after['latest_decision'] as Map)['verdict'], 'may');
    expect(after['decision_stale'], isFalse);
    expect(after['prod_locked'], isFalse);
  }, skip: skip);

  test('3. answer changed after MAY: decision_stale, close refused (decision_out_of_date), MAY again, OK', () async {
    final form = (await imi.formFor(ridMain))!;
    final temp = (form['items'] as List).cast<Map>().firstWhere((i) => i['kind'] == 'reading' && i['group_key'] == 'per_chiller');
    final key = '${temp['item_key']}#1';
    final cur = ((await imi.day(ridMain)).data['values'] as Map)[key] as Map;
    final next = (rules.parseReading((num.parse(cur['value'].toString()) - 1).toString())).$1!; // still valid, different
    final d1 = await imi.setAnswer(ridMain, key, {'value': next});
    expect(d1.data['decision_stale'], isTrue, reason: 'the phone must show the decision as out of date at once');
    await syncAll(imi);
    await expectNothingRefused('changed answer');
    expect((await imi.day(ridMain)).data['decision_stale'], isTrue);
    final srv = await serverState(ridMain);
    expect(srv['morning_state'], 'out_of_date');

    // The data layer itself refuses a stale close (same code and wording as the server) and queues NOTHING.
    await expectLater(
      imi.closeDaySigned(ridMain, signaturePng: signaturePngDataUrl()),
      throwsA(isA<ImiException>().having((e) => e.code, 'code', 'decision_out_of_date')
          .having((e) => e.message, 'message', predicate<String>((s) { expectPlain(s); return true; }))),
    );
    final data = await stateAfterSync(ridMain);
    expect((await imi.notAccepted()).where((n) => (n['message'] as Map)['type'] == 'morning.close'), isEmpty);
    expect(data['closed'], isNull, reason: 'a refused close must not show the day closed');
    expect((await serverState(ridMain))['closed'], isFalse);

    await imi.decide(ridMain, may: true, reasons: '');
    final after = await stateAfterSync(ridMain);
    await expectNothingRefused('MAY again');
    expect(after['decision_stale'], isFalse);
    final srv2 = await serverState(ridMain);
    expect(srv2['morning_state'], 'decided_may');
    expect((srv2['decision'] as Map)['decision_seq'], 2);
  }, skip: skip);

  test('4. non-conformances Minor, Major (immediate action), Critical: CAR numbers on the server; Critical blocks nothing', () async {
    final before = ((await serverState(ridMain))['cars'] as List).length;
    final minor = await imi.raiseNonConformance(ridMain, level: 'Minor', description: 'E2E minor: soap dispenser empty at basin 2',
        extra: {'area': 'Slaughter floor', 'category': 'Hygiene'});
    final major = await imi.raiseNonConformance(ridMain, level: 'Major', description: 'E2E major: chiller door seal torn',
        extra: {'area': 'Chiller', 'category': 'Equipment', 'immediate_action': 'Product moved to chiller 2'});
    final critical = await imi.raiseNonConformance(ridMain, level: 'Critical', description: 'E2E critical: faecal contamination on carcass',
        extra: {'area': 'Evisceration', 'category': 'Hygiene', 'immediate_action': 'Line stopped, carcass trimmed'});
    expect(critical['urgent'], isTrue);
    final data = await stateAfterSync(ridMain);
    await expectNothingRefused('NCs');
    for (final m in [minor, major, critical]) {
      final rs = net.resultsFor(m['message_id'] as String);
      expect(rs.where((r) => r['outcome'] == 'accepted'), isNotEmpty, reason: '${m['payload']['level']} not accepted: $rs');
      expect(rs.first['car_number'], matches(RegExp(r'^\d{6}-.+-\d{3}$')));
    }
    final srv = await serverState(ridMain);
    final cars = (srv['cars'] as List).cast<Map>();
    expect(cars.length, before + 3);
    expect(cars.map((c) => c['level']).toSet(), containsAll(['Minor', 'Major', 'Critical']));
    expect((srv['open_holds'] as List), hasLength(1));
    final local = await imi.cars(ridMain); // this day's CARs, then earlier days' still to follow up (follow_up: true)
    expect(local.where((c) => c['follow_up'] != true).length, before + 3);
    // ignore: avoid_print
    print('CARs: ${cars.map((c) => '${c['car_number']} ${c['level']}').join(', ')}');
    // The Critical does NOT block: Production stays open, MAY stands, a production entry is accepted.
    expect(data['prod_locked'], isFalse);
    expect((data['holds'] as List), hasLength(1));
    expect(srv['morning_state'], 'decided_may');
    expect(srv['instruction_active'], isFalse);
    final prod = await imi.setAnswer(ridMain, 'prod.count', {'value': '12'});
    expect(prod.recordId, ridMain);
    await syncAll(imi);
    await expectNothingRefused('production entry after a Critical');
  }, skip: skip);

  test('5. close the Morning with a real PNG signature; after the close the inspector\'s edits are refused', () async {
    final png = signaturePngDataUrl();
    await imi.closeDaySigned(ridMain, signaturePng: png, otherIssues: 'E2E: none');
    final data = await stateAfterSync(ridMain);
    await expectNothingRefused('close');
    expect(data['closed'], isNotNull);
    final srv = await serverState(ridMain);
    expect(srv['closed'], isTrue);
    expect(srv['closed_at'], isNotNull);

    // Edits after the close: an answer and a MAY are refused by FSA (record_closed), and say so in plain words.
    final form = (await imi.formFor(ridMain))!;
    final yn = (form['items'] as List).cast<Map>().firstWhere((i) => i['kind'] == 'yes_no' && i['group_key'] != 'per_chiller' && !i['item_key'].toString().startsWith('am.'));
    final key = '${yn['item_key']}#1';
    final was = (srv['values'] as Map)[key];
    final flipped = (was as Map)['answer'] == 'yes' ? 'no' : 'yes';
    Object? blocked;
    try {
      await imi.setAnswer(ridMain, key, {'answer': flipped});
    } on ImiException catch (e) {
      blocked = e; // the data layer refusing it on the phone is fine too
    }
    if (blocked == null) {
      await syncAll(imi);
      final na = await imi.notAccepted();
      final r = na.where((n) => (n['message'] as Map)['type'] == 'entry.set').toList();
      expect(r, isNotEmpty, reason: 'an answer after the close must be refused');
      expect(r.last['reason_code'], 'record_closed');
      expectPlain(r.last['sentence'] as String);
    }
    final srv2 = await serverState(ridMain);
    expect((srv2['values'] as Map)[key], was, reason: 'the server answer must not change after the close');
    expect(srv2['closed'], isTrue);
    // After the refusal the phone should show what FSA holds, not the refused answer.
    final shown = ((await imi.day(ridMain)).data['values'] as Map)[key];
    // ignore: avoid_print
    if (shown.toString() != was.toString()) print('NOTE: after the refused edit the phone still shows $shown (server $was)');
    await imi.clearNotAccepted();
  }, skip: skip);

  test('6. may NOT with reasons, then resolution, then MAY (own shift)', () async {
    final d = await imi.openShift(bravo.id, today, shiftName('stop'));
    ridStop = d.recordId;
    await syncAll(imi);
    await answerEverything(ridStop);
    await syncAll(imi);
    await expectNothingRefused('answers (stop day)');
    final reasons = 'E2E: water supply pressure too low at the carcass wash';
    final form = (await imi.formFor(ridStop))!;
    expect(rulesImpl.canDecide(form, (await imi.day(ridStop)).data, 'not', ''), isFalse, reason: 'NOT needs reasons');
    expect(rulesImpl.canDecide(form, (await imi.day(ridStop)).data, 'not', reasons), isTrue);
    await imi.decide(ridStop, may: false, reasons: reasons);
    var data = await stateAfterSync(ridStop);
    await expectNothingRefused('NOT');
    var srv = await serverState(ridStop);
    expect((srv['decision'] as Map)['verdict'], 'not');
    expect((srv['decision'] as Map)['reasons'], reasons);
    expect(srv['needs_resolution'], isTrue);
    expect(srv['instruction_active'], isTrue);
    expect(data['needs_resolution'], isTrue);
    expect(data['prod_locked'], isTrue);
    expect(rulesImpl.canDecide(form, data, 'may', '', needsResolution: data['needs_resolution'] == true), isFalse,
        reason: 'the MAY button stays off until the stop is resolved');

    await imi.send(ridStop, 'resolution.record', {'text': 'E2E: pump replaced, pressure back to normal'});
    data = await stateAfterSync(ridStop);
    await expectNothingRefused('resolution');
    srv = await serverState(ridStop);
    expect(((srv['decision'] as Map)['resolution'] as Map?)?['text'], 'E2E: pump replaced, pressure back to normal');
    expect(srv['needs_resolution'], isFalse);
    expect(data['needs_resolution'], isFalse);

    await imi.decide(ridStop, may: true, reasons: '');
    data = await stateAfterSync(ridStop);
    await expectNothingRefused('MAY after resolution');
    srv = await serverState(ridStop);
    expect((srv['decision'] as Map)['verdict'], 'may');
    expect(srv['morning_state'], 'decided_may');
    expect(srv['instruction_active'], isFalse);
    expect(data['prod_locked'], isFalse);
  }, skip: skip);

  test('7. offline: changes queue on the phone, then all are accepted exactly once when signal returns', () async {
    net.offline = true;
    final before = net.syncs.length;
    final d = await imi.openShift(bravo.id, today, shiftName('offline'));
    ridOff = d.recordId;
    await imi.setAnswer(ridOff, 'pre.soap', {'answer': 'yes'});
    await imi.setAnswer(ridOff, 'pre.floor', {'answer': 'yes'});
    await imi.setAnswer(ridOff, 'pre.stun_eq', {'answer': 'yes'});
    await imi.raiseNonConformance(ridOff, level: 'Minor', description: 'E2E offline: hand-wash basin paper towels missing',
        extra: {'area': 'Lairage', 'category': 'Hygiene'});
    await imi.syncNow();
    await Future<void>.delayed(const Duration(seconds: 1));
    final queued = [for (final m in ((await store.get('outbox')) as Map)['items'] as List) (m as Map)['message_id'] as String];
    expect(queued, hasLength(5), reason: 'day.open + 3 answers + 1 NC wait on the phone');
    expect(net.syncs.length, before, reason: 'nothing reached the server while offline');
    expect(net.refusedOffline, greaterThan(0));
    expect((await imi.day(ridOff)).data['waiting_to_send'], hasLength(5));
    expect(((await imi.day(ridOff)).data['values'] as Map)['pre.soap#1'], {'answer': 'yes'}, reason: 'the phone shows the change at once');

    net.offline = false;
    await syncAll(imi);
    await expectNothingRefused('after signal returned');
    expect(await pending(imi), 0);
    for (final id in queued) {
      final rs = net.resultsFor(id);
      expect(rs, hasLength(1), reason: 'message $id answered ${rs.length} times');
      expect(rs.single['outcome'], 'accepted');
      expect(rs.single['duplicate'], isFalse);
    }
    final srv = await serverState(ridOff);
    expect((srv['values'] as Map)['pre.soap#1'], {'answer': 'yes'});
    expect((srv['values'] as Map)['pre.floor#1'], {'answer': 'yes'});
    expect((srv['values'] as Map)['pre.stun_eq#1'], {'answer': 'yes'});
    expect((srv['cars'] as List), hasLength(1), reason: 'exactly one CAR, no duplicate');
  }, skip: skip);

  test('8. retry idempotency: the server\'s answer is lost, the same stored message is resent, server says duplicate', () async {
    final seqBefore = (await serverState(ridOff))['last_chain_seq'] as int;
    final nBefore = net.syncs.length;
    net.dropNextSyncAnswer = true;
    await imi.setAnswer(ridOff, 'pre.stun_area', {'answer': 'yes'});
    await waitFor(() => net.syncs.length > nBefore, what: 'the first send');
    final first = net.syncs[nBefore];
    expect(first.dropped, isTrue);
    final sentMsg = first.messages.single;
    final firstResult = ((first.body as Map)['results'] as List).single as Map;
    expect(firstResult['outcome'], 'accepted');
    expect(await pending(imi), 1, reason: 'with no answer the message stays in the outbox');

    await syncAll(imi);
    await expectNothingRefused('resend');
    final resends = net.syncs.skip(nBefore + 1).where((s) => s.messages.any((m) => m['message_id'] == sentMsg['message_id'])).toList();
    expect(resends, hasLength(1));
    final again = resends.single.messages.firstWhere((m) => m['message_id'] == sentMsg['message_id']);
    expect(again, sentMsg, reason: 'the stored message must be resent unchanged');
    final r2 = ((resends.single.body as Map)['results'] as List).cast<Map>().firstWhere((r) => r['message_id'] == sentMsg['message_id']);
    expect(r2['outcome'], 'accepted');
    expect(r2['duplicate'], isTrue);
    expect(r2['chain_seq'], firstResult['chain_seq']);
    final srv = await serverState(ridOff);
    expect(srv['last_chain_seq'], seqBefore + 1, reason: 'one ledger line, not two');
    expect((srv['value_seqs'] as Map)['pre.stun_area#1'], firstResult['chain_seq']);
    expect(await pending(imi), 0);

    // And a raw resend of the very same stored message, outside the app: still a duplicate, nothing doubled.
    final auth = (await store.get('auth')) as Map;
    final raw = await imi.api.sync(auth['token'] as String,
        {'device_id': auth['device_id'], 'device_time': isoMs(DateTime.now()), 'app_version': 'flutter-e2e', 'messages': [sentMsg]});
    expect(raw.status, 200);
    final r3 = (raw.map['results'] as List).single as Map;
    expect(r3['duplicate'], isTrue);
    expect(r3['outcome'], 'accepted');
    expect((await serverState(ridOff))['last_chain_seq'], seqBefore + 1);
  }, skip: skip);

  test('9. auth: bad password = plain error; garbage or revoked pass = pass dropped, sign in again, outbox kept', () async {
    final s9 = MemoryKvStore();
    final a = ImiServicesImpl(api: newApi(), store: s9, autoSync: false);
    await a.init();
    try {
      await a.signIn(login, 'not-the-password-e2e');
      fail('a wrong password must be refused');
    } on ImiException catch (e) {
      expect(e.code, 'auth');
      expectPlain(e.message);
      expect(a.session, isNull);
    }
    await a.signIn(login, password);
    final ab = (await a.abattoirs()).firstWhere((x) => x.code == 'PR-BRAVO');
    final d = await a.openShift(ab.id, today, shiftName('auth'));
    await syncAll(a);
    expect(await a.notAccepted(), isEmpty);

    for (final kind in ['garbage', 'revoked']) {
      final auth = Map<String, dynamic>.from((await s9.get('auth')) as Map);
      if (kind == 'garbage') {
        await a.api.logout(auth['token'] as String); // tidy: this device is not used again
        await s9.put('auth', {...auth, 'token': 'garbage-pass-${'x' * 30}'});
      } else {
        expect((await a.api.logout(auth['token'] as String)).status, 200); // the server revokes the pass (as when it runs out)
      }
      final b = ImiServicesImpl(api: newApi(), store: s9, autoSync: false); // the app restarted with this pass on the phone
      await b.init();
      expect(b.session, isNotNull);
      final errors = <String>[];
      final sub = b.syncStatus.listen((st) {
        if (st.lastError != null) errors.add(st.lastError!);
      });
      final key = kind == 'garbage' ? 'pre.soap' : 'pre.floor';
      await b.setAnswer(d.recordId, key, {'answer': 'yes'});
      await b.syncNow();
      await waitFor(() async => b.session == null, what: '$kind pass dropped');
      expect(await s9.get('auth'), isNull, reason: 'the pass is forgotten on the phone');
      final items = (((await s9.get('outbox')) as Map)['items'] as List);
      expect(items, hasLength(1), reason: 'the outbox is kept ($kind)');
      expect(errors, isNotEmpty, reason: 'the person is told to sign in again');
      expectPlain(errors.last);
      await sub.cancel();
      await b.signIn(login, password);
      await syncAll(b);
      expect(await b.notAccepted(), isEmpty);
      expect(await pending(b), 0, reason: 'the kept message was sent after signing in again ($kind)');
      final st = await b.api.recordState(await token(s9), d.recordId);
      expect((st.map['values'] as Map)['$key#1'], {'answer': 'yes'});
      if (kind == 'revoked') await b.signOut();
      await b.dispose();
    }
    await a.dispose();
  }, skip: skip);

  test('10. a server refusal (too_many_decimals sent raw) reaches the user in plain English', () async {
    final form = (await imi.formFor(ridOff))!;
    final temp = (form['items'] as List).cast<Map>().firstWhere((i) => i['kind'] == 'reading' && i['group_key'] == 'per_chiller');
    const typed = '4.123';
    expect(rules.parseReading(typed).$2, 'too_many_decimals', reason: 'the screens block this before saving');
    await imi.setAnswer(ridOff, '${temp['item_key']}#1', {'value': typed}); // bypass the screen check: the server must refuse
    final data = await stateAfterSync(ridOff);
    final na = await imi.notAccepted();
    final r = na.where((n) => n['reason_code'] == 'too_many_decimals').toList();
    expect(r, hasLength(1), reason: 'got $na');
    final sentence = r.single['sentence'] as String;
    expectPlain(sentence);
    expect(sentence, contains('2 decimals'));
    expect((data['refusedEntries'] as Map).containsKey('${temp['item_key']}#1'), isTrue);
    expect(((await serverState(ridOff))['values'] as Map).containsKey('${temp['item_key']}#1'), isFalse);
    // ignore: avoid_print
    print('refusal shown: "$sentence"');
    await imi.clearNotAccepted();
  }, skip: skip);
}
