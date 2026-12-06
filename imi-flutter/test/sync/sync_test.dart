import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show morningFingerprint;
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/outbox.dart';
import 'package:imi_inspector/sync/seen.dart';
import 'package:imi_inspector/sync/store.dart';

import '../e2e/helpers.dart' show validMorningAnswers;

Map<String, dynamic> msg(String id, String type, String rid, Map<String, dynamic> payload) =>
    {'message_id': id, 'type': type, 'record_id': rid, 'entered_at': '2026-11-26T05:00:00.000Z', 'base_chain_seq': null, 'payload': payload};

const abA = 'aaaaaaaa-0000-4000-8000-00000000000a';
const abB = 'aaaaaaaa-0000-4000-8000-00000000000b';

/// A fake Django: two people (Ann with Alpha, Ben with Bravo); records every sync call.
class FakeServer {
  final List<Map<String, dynamic>> syncCalls = [];
  final List<http.BaseRequest> requests = [];
  int syncStatus = 200;
  String Function(Map m)? outcomeFor; // accepted by default
  String rejectCode = 'bad_answer';
  int seq = 10;
  // the record state the server holds (one record is enough here); an accepted entry.set lands in it
  Map<String, dynamic> stateValues = {};
  Map<String, dynamic> stateSeqs = {};

  MockClient client() => MockClient((req) async {
        requests.add(req);
        final path = req.url.path.replaceFirst('/api/v1/', '');
        final tok = (req.headers['Authorization'] ?? '').replaceFirst('Bearer ', '');
        Map<String, dynamic> person(String who) => {
              'person_id': who == 'ann' ? 'p-ann' : 'p-ben', 'login_hint': who, 'display_name': who.toUpperCase(),
              'roles': ['inspector'], 'assignments': [], 'permissions': ['sync.morning'],
            };
        http.Response j(Object o, [int s = 200]) => http.Response(jsonEncode(o), s, headers: {'content-type': 'application/json'});
        switch (path) {
          case 'auth/login':
            final b = jsonDecode(req.body) as Map;
            if (b['password'] != 'pw') return j({'detail': 'Sign-in refused.'}, 401);
            return j({'token': 'tok-${b['login_name']}', 'device_id': '11111111-2222-4333-8444-555555555555', ...person(b['login_name'] as String)});
          case 'setup':
            final ab = tok == 'tok-ann' ? abA : abB;
            return j({
              'abattoirs': [{'abattoir_id': ab, 'code': tok == 'tok-ann' ? 'PR-ALPHA' : 'PR-BRAVO', 'name': 'X', 'species_group': 'red_meat', 'chiller_count': 2}],
              'forms': {'RM-MORNING': {'version_no': 2, 'form_version_id': FakeServices.formVersionId}},
              'site_settings': {ab: {'pre.ster': 5, 'pre.hw': 5}},
            });
          case 'forms/RM-MORNING/current':
            return j(FakeServices.form());
          case 'phone/fsa-people':
            return j({'person_id': 'p-ann', 'abattoirs': {abA: [{'person_id': 'p-sam', 'display_name': 'Sam', 'role': 'veterinarian'}]}});
          case 'sync':
            final b = jsonDecode(req.body) as Map<String, dynamic>;
            syncCalls.add(b);
            if (syncStatus != 200) return j({'detail': 'x'}, syncStatus);
            final results = <Map<String, dynamic>>[];
            for (final m in (b['messages'] as List).cast<Map>()) {
              final outcome = outcomeFor?.call(m) ?? 'accepted';
              final r = <String, dynamic>{
                'message_id': m['message_id'], 'outcome': outcome, 'reason_code': outcome == 'rejected' ? rejectCode : null,
                'received_at': '2026-11-26T07:00:00+02:00', 'warnings': [],
              };
              if (m['type'] == 'entry.set' && outcome == 'accepted') {
                r['chain_seq'] = ++seq;
                final p = Map<String, dynamic>.from(m['payload'] as Map);
                final k = '${p.remove('item_key')}#${p.remove('slot')}';
                if (p.remove('clear') == true) {
                  stateValues.remove(k);
                } else {
                  stateValues[k] = p;
                }
                stateSeqs[k] = seq;
              }
              results.add(r);
            }
            return j({'server_time': '2026-11-26T07:00:00+02:00', 'results': results});
          case 'me/notifications':
            return j({'notifications': []});
        }
        if (path.endsWith('/state')) return j({'values': stateValues, 'last_chain_seq': seq, 'value_seqs': stateSeqs, 'held_count': 0});
        return j({'detail': 'not found'}, 404);
      });
}

ImiServicesImpl make(FakeServer s, MemoryKvStore store, {DateTime? at}) => ImiServicesImpl(
    api: ApiClient(client: s.client(), baseUrl: 'https://test.invalid'), store: store, autoSync: false,
    now: () => at ?? DateTime.utc(2026, 11, 26, 5, 0, 0));

void main() {
  group('ids', () {
    test('record id equals the server (Python uuid5)', () {
      expect(recordId('11111111-1111-1111-1111-111111111111', '2027-01-04', 'Shift 1'), 'f11c7a4d-428b-523d-a976-cf2cf37f56ae');
      expect(uuid5('6ba7b810-9dad-11d1-80b4-00c04fd430c8', 'python.org'), '886313e1-3b8a-5372-9b90-0c9aee199e5d');
    });
    test('SA date is UTC+2 and ISO times are toISOString', () {
      expect(saDate(DateTime.utc(2026, 11, 26, 21, 59)), '2026-11-26');
      expect(saDate(DateTime.utc(2026, 11, 26, 22, 0)), '2026-11-27');
      expect(isoMs(DateTime.utc(2026, 1, 2, 3, 4, 5, 6)), '2026-01-02T03:04:05.006Z');
      expect(RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$').hasMatch(uuid4()), isTrue);
    });
  });

  group('outbox', () {
    test('urgent marks, owner notes stripped on the wire, urgent records first but in their own order', () {
      final ob = Outbox();
      ob.add(msg('1', 'entry.set', 'r1', {'item_key': 'pre.soap', 'slot': 1, 'answer': 'yes'}), 'p:a', 'A');
      ob.add(msg('2', 'entry.set', 'r2', {'item_key': 'pre.soap', 'slot': 1, 'answer': 'no'}), 'p:a', 'A');
      ob.add(msg('3', 'decision.record', 'r2', {'verdict': 'not', 'reasons': 'x'}), 'p:a', 'A');
      ob.add(msg('4', 'entry.set', 'r1', {'item_key': 'pre.soap', 'slot': 1, 'answer': 'no'}), 'p:b', 'B');
      expect(ob.items[2]['urgent'], isTrue);
      expect(ob.items[0]['urgent'], isFalse);
      expect(nextBatch(ob, owner: 'p:a').map((x) => x['message_id']), ['2', '3', '1']);
      final w = wire(ob.items[0]);
      expect(w.containsKey('owner') || w.containsKey('ownerLabel'), isFalse);
      expect(w['urgent'], isFalse);
      expect(isUrgent(msg('x', 'entry.set', 'r', {'item_key': 'am.notifiable', 'status': 'suspected'})), isTrue);
      expect(isUrgent(msg('x', 'nc.raise', 'r', {'level': 'Critical'})), isTrue);
    });

    test('accepted / held / rejected', () {
      final ob = Outbox();
      for (final id in ['a', 'h', 'r']) {
        ob.add(msg(id, 'entry.set', 'r1', {'item_key': 'k$id', 'slot': 1, 'answer': 'yes'}));
      }
      final sent = nextBatch(ob);
      final out = applyResults(ob, sent, 200, {
        'results': [
          {'message_id': 'a', 'outcome': 'accepted', 'received_at': '2026-11-26T07:00:01+02:00'},
          {'message_id': 'h', 'outcome': 'held', 'received_at': '2026-11-26T07:00:02+02:00'},
          {'message_id': 'r', 'outcome': 'rejected', 'reason_code': 'bad_answer', 'received_at': '2026-11-26T07:00:00+02:00'},
        ]
      });
      expect(ob.items, isEmpty);
      expect(ob.held.length, 1);
      expect(shownNeeds(ob).single['reason_code'], 'bad_answer');
      expect(out.refused.single['item_key'], 'kr');
      expect(ob.lastReceived, '2026-11-26T07:00:02+02:00');
      // a later accepted message of the same kind resolves the line
      ob.add(msg('r2', 'entry.set', 'r1', {'item_key': 'kr', 'slot': 1, 'answer': 'no'}));
      applyResults(ob, nextBatch(ob), 200, {'results': [{'message_id': 'r2', 'outcome': 'accepted'}]});
      expect(shownNeeds(ob), isEmpty);
    });

    test('no answer keeps everything and backs off; 422 splits; 401/403 sign in', () {
      final ob = Outbox();
      ob.add(msg('1', 'entry.set', 'r', {}));
      ob.add(msg('2', 'entry.set', 'r', {}));
      final o0 = applyResults(ob, nextBatch(ob), 0, null);
      expect(o0.retry, isTrue);
      expect(ob.items.length, 2);
      expect(retryDelay(ob.attempts), const Duration(seconds: 2));
      expect([for (var i = 1; i <= 7; i++) retryDelay(i).inSeconds], [2, 4, 8, 16, 32, 60, 60]);
      applyResults(ob, nextBatch(ob), 422, {'detail': 'bad'});
      expect(ob.single, isTrue);
      expect(nextBatch(ob).length, 1);
      applyResults(ob, nextBatch(ob), 422, {'detail': 'bad'});
      expect(ob.items.single['message_id'], '2');
      expect(shownNeeds(ob).single['reason_code'], 'malformed');
      expect(ob.single, isFalse);
      expect(applyResults(ob, nextBatch(ob), 401, null).signIn, isTrue);
      expect(applyResults(ob, nextBatch(ob), 403, null).signIn, isTrue);
      expect(ob.items.length, 1);
    });

    test('a refused stop stays NOT SENT after "I have read these"; snapshots are independent', () {
      final ob = Outbox();
      ob.add(msg('s', 'decision.record', 'r', {'verdict': 'not'}));
      applyResults(ob, nextBatch(ob), 200, {'results': [{'message_id': 's', 'outcome': 'rejected', 'reason_code': 'malformed'}]});
      final c = clearRead(ob);
      expect(shownNeeds(c).single['notSent'], isTrue);
      final copy = ob.copy();
      copy.add(msg('z', 'entry.set', 'r', {}));
      expect(ob.items, isEmpty);
    });

    test('undoRefused marks a refused answer and a refused decision', () {
      final day = {'decisions': [{'message_id': 'd1', 'verdict': 'may'}], 'values': {}};
      final u = undoRefused(day, [
        {'type': 'decision.record', 'message_id': 'd1', 'reason_code': 'decision_out_of_date'},
        {'type': 'entry.set', 'message_id': 'e1', 'item_key': 'pre.soap', 'slot': 1, 'reason_code': 'bad_answer'},
      ])!;
      expect((u['decisions'] as List).first['refused'], 'decision_out_of_date');
      expect((u['refusedEntries'] as Map)['pre.soap#1']['reason_code'], 'bad_answer');
    });
  });

  group('seen', () {
    test('base numbers and merge', () {
      var day = <String, dynamic>{'values': {'a#1': {'answer': 'yes'}}, 'seenSeq': 5};
      expect(baseFor(day, 'a#1'), 5);
      day = {...day, 'shown': markSeen(day, 'a#1', 5)};
      expect(markSeen(day, 'a#1', 9)['a#1'], 5); // the first typing wins
      final m = mergeSnapshot(day, {'values': {'a#1': {'answer': 'no'}, 'b#1': {'answer': 'yes'}}, 'value_seqs': {'a#1': 7, 'b#1': 6}, 'last_chain_seq': 7}, {});
      expect(m['values']['a#1'], {'answer': 'no'});
      expect((m['serverChanges'] as List).single['from'], {'answer': 'yes'});
      expect(m['shown'], {'a#1': 7, 'b#1': 6});
      expect(m['seenSeq'], 7);
      final p = mergeSnapshot(day, {'values': {'a#1': {'answer': 'no'}}, 'last_chain_seq': 8}, {'a#1'});
      expect(p['values']['a#1'], {'answer': 'yes'}); // waiting to be sent: left alone
    });

    test('a refused answer rolls back to the last accepted one; the next snapshot decides that slot', () {
      // nothing accepted before: the refused answer goes
      var day = <String, dynamic>{'values': {'a#1': {'answer': 'no'}}, 'shown': {'a#1': 5}, 'seenSeq': 5, 'server': null};
      var u = undoRefused(day, [{'type': 'entry.set', 'message_id': 'e1', 'item_key': 'a', 'slot': 1, 'reason_code': 'record_closed'}])!;
      expect((u['values'] as Map).containsKey('a#1'), isFalse);
      expect((u['refusedEntries'] as Map)['a#1']['reason_code'], 'record_closed');
      expect(u['resync'], ['a#1']);
      // the server holds an OLDER answer (seq 3 < seenSeq 5): taken anyway, once
      final m = mergeSnapshot(u, {'values': {'a#1': {'answer': 'yes'}}, 'value_seqs': {'a#1': 3}, 'last_chain_seq': 6}, {});
      expect(m['values']['a#1'], {'answer': 'yes'});
      expect(m['shown']['a#1'], 3);
      expect(m['resync'], isEmpty);
      // the phone's own accepted answer (newer than the snapshot) wins over the snapshot
      day = noteAccepted({'values': {'a#1': {'answer': 'yes'}}, 'server': {'values': {}, 'last_chain_seq': 4}}, 'a#1', 7,
          payload: {'item_key': 'a', 'slot': 1, 'answer': 'yes'});
      day = {...day, 'values': {'a#1': {'answer': 'no'}}};
      u = undoRefused(day, [{'type': 'entry.set', 'message_id': 'e2', 'item_key': 'a', 'slot': 1, 'reason_code': 'record_closed'}])!;
      expect(u['values']['a#1'], {'answer': 'yes'});
      expect(u['shown']['a#1'], 7);
      // a newer answer still waiting to be sent is not rolled back
      u = undoRefused(day, [{'type': 'entry.set', 'message_id': 'e2', 'item_key': 'a', 'slot': 1, 'reason_code': 'record_closed'}],
          keepValues: {'a#1'})!;
      expect(u['values']['a#1'], {'answer': 'no'});
    });
  });

  group('ImiServicesImpl', () {
    test('sign-in sends the page mark and no Authorization before a pass (site password retired), Bearer only after', () async {
      final s = FakeServer();
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await expectLater(imi.signIn('ann', 'bad'), throwsA(isA<ImiException>().having((e) => e.code, 'code', 'auth')));
      await imi.signIn('ann', 'pw');
      final login = s.requests.firstWhere((r) => r.url.path.endsWith('auth/login'));
      expect(login.headers['X-IMI-Phone-Page'], '2');
      expect(login.headers.containsKey('Authorization'), isFalse, reason: 'the retired site password is never sent');
      final setup = s.requests.firstWhere((r) => r.url.path.endsWith('/setup'));
      expect(setup.headers['Authorization'], 'Bearer tok-ann');
      expect(setup.headers['X-IMI-Phone-Page'], '2');
      expect(imi.session!.personId, 'p-ann');
      expect((await imi.abattoirs()).single.code, 'PR-ALPHA');
      expect((await imi.fsaStaff()).single['display_name'], 'Sam');
    });

    test('open a day and answer: message format, accepted, seen number noted', () async {
      final s = FakeServer();
      final store = MemoryKvStore();
      final imi = make(s, store);
      await imi.init();
      await imi.signIn('ann', 'pw');
      await imi.syncNow();
      final d = await imi.openDay(abA, '2026-11-26');
      expect(d.recordId, recordId(abA, '2026-11-26', 'Shift 1'));
      expect(d.data['settings'], {'pre.ster': 5, 'pre.hw': 5});
      await imi.setAnswer(d.recordId, 'pre.soap', true);
      await imi.syncNow();
      final msgs = [for (final c in s.syncCalls) ...(c['messages'] as List).cast<Map>()];
      expect(msgs.map((m) => m['type']), ['day.open', 'entry.set']);
      final open = msgs[0];
      expect(open.keys.toSet(), {'message_id', 'type', 'record_id', 'form_version_id', 'entered_at', 'base_chain_seq', 'payload', 'urgent'});
      expect(open['payload'], {'abattoir_id': abA, 'record_date': '2026-11-26', 'shift': 'Shift 1'});
      expect(open['entered_at'], '2026-11-26T05:00:00.000Z');
      expect(msgs[1]['payload'], {'item_key': 'pre.soap', 'slot': 1, 'answer': 'yes'});
      expect(s.syncCalls.first['device_id'], '11111111-2222-4333-8444-555555555555');
      final after = await imi.day(d.recordId);
      expect(after.data['shown']['pre.soap#1'], isA<int>());
      expect(after.data['waiting_to_send'], isEmpty);
      // persisted: a new instance on the same store sees the day and an empty outbox
      final again = make(s, store);
      await again.init();
      expect((await again.days()).single.recordId, d.recordId);
    });

    test('a retry resends the stored message unchanged', () async {
      final s = FakeServer()..syncStatus = 503;
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await imi.signIn('ann', 'pw');
      await imi.openDay(abA, '2026-11-26');
      await imi.syncNow();
      s.syncStatus = 200;
      await imi.syncNow();
      final sent = [for (final c in s.syncCalls) jsonEncode(c['messages'])];
      expect(sent.length, greaterThanOrEqualTo(2));
      expect(sent.first, sent.last);
    });

    test('a refused answer is set aside and marked on the day', () async {
      final s = FakeServer();
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await imi.signIn('ann', 'pw');
      final d = await imi.openDay(abA, '2026-11-26');
      s.outcomeFor = (m) => m['type'] == 'entry.set' ? 'rejected' : 'accepted';
      await imi.setAnswer(d.recordId, 'pre.soap', 'maybe');
      await imi.syncNow();
      final na = await imi.notAccepted();
      expect(na.single['reason_code'], 'bad_answer');
      expect(na.single['sentence'], startsWith('This answer was NOT accepted by FSA.'));
      expect((await imi.day(d.recordId)).data['refusedEntries']['pre.soap#1']['reason_code'], 'bad_answer');
      await imi.clearNotAccepted();
      expect(await imi.notAccepted(), isEmpty);
    });

    test('a failed save keeps nothing (no answer without its message)', () async {
      final s = FakeServer();
      final store = MemoryKvStore();
      final imi = make(s, store);
      await imi.init();
      await imi.signIn('ann', 'pw');
      final d = await imi.openDay(abA, '2026-11-26');
      store.failNext = true;
      await expectLater(imi.setAnswer(d.recordId, 'pre.soap', true), throwsA(isA<ImiException>().having((e) => e.code, 'code', 'save_failed')));
      expect((await imi.day(d.recordId)).data['values'], isEmpty);
    });

    test('days and unsent work are kept per person', () async {
      final s = FakeServer()..syncStatus = 503;
      final store = MemoryKvStore();
      final imi = make(s, store);
      await imi.init();
      await imi.signIn('ann', 'pw');
      await imi.openDay(abA, '2026-11-26');
      await imi.localSignOut(); // PIN lock-out: work kept
      expect(imi.session, isNull);
      await imi.signIn('ben', 'pw');
      expect(await imi.days(), isEmpty); // Ann's day is not shown to Ben
      s.syncStatus = 200;
      s.syncCalls.clear();
      await imi.syncNow();
      expect(s.syncCalls, isEmpty); // Ann's unsent day.open never goes out under Ben's sign-in
      await imi.localSignOut();
      await imi.signIn('ann', 'pw');
      expect((await imi.days()).length, 1);
      await imi.syncNow();
      expect((s.syncCalls.single['messages'] as List).single['type'], 'day.open');
    });

    test('401 from the sync drops the pass and keeps the outbox', () async {
      final s = FakeServer();
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await imi.signIn('ann', 'pw');
      s.syncStatus = 401;
      await imi.openDay(abA, '2026-11-26');
      await imi.syncNow();
      expect(imi.session, isNull);
      await imi.signIn('ann', 'pw');
      s.syncStatus = 200;
      await imi.syncNow();
      expect((s.syncCalls.last['messages'] as List).single['type'], 'day.open');
    });

    test('decide sends the rules fingerprint; close needs a signature', () async {
      final s = FakeServer();
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await imi.signIn('ann', 'pw');
      final d = await imi.openDay(abA, '2026-11-26');
      final r = await imi.decide(d.recordId, may: false, reasons: 'no water');
      expect(r.data['needs_resolution'], isTrue);
      expect(r.data['prod_locked'], isTrue);
      await expectLater(imi.closeDay(d.recordId), throwsA(isA<ImiException>().having((e) => e.code, 'code', 'signature_required')));
      await imi.syncNow();
      final dm = [for (final c in s.syncCalls) ...(c['messages'] as List).cast<Map>()].firstWhere((m) => m['type'] == 'decision.record');
      expect(dm['urgent'], isTrue);
      expect((dm['payload'] as Map)['phone_facts_hash'], matches(RegExp(r'^[0-9a-f]{64}$')));
    });
  });

  group('refused answers and the close guard', () {
    const settings = {'pre.ster': 5, 'pre.hw': 5};
    final form = {...FakeServices.form(), 'settings': settings};
    final complete = validMorningAnswers(form, 2, settings);

    Future<(ImiServicesImpl, String)> openWith(FakeServer s, Map<String, Map<String, dynamic>> serverValues) async {
      s.stateValues = {for (final e in serverValues.entries) e.key: {...e.value}};
      s.stateSeqs = {for (final k in serverValues.keys) k: 3};
      final imi = make(s, MemoryKvStore());
      await imi.init();
      await imi.signIn('ann', 'pw');
      final d = await imi.openDay(abA, '2026-11-26');
      await imi.syncNow();
      return (imi, d.recordId);
    }

    List<Map> sentOf(FakeServer s) => [for (final c in s.syncCalls) ...(c['messages'] as List).cast<Map>()];

    test('a refused answer rolls back to the server value and the fingerprint equals the server facts_hash', () async {
      final s = FakeServer();
      final (imi, rid) = await openWith(s, complete);
      expect((await imi.day(rid)).data['values'], complete);
      final serverFh = morningFingerprint(form, 2, s.stateValues);
      expect((await imi.day(rid)).data['facts_hash'], serverFh);
      final was = complete['pre.soap#1']!['answer'];
      s.outcomeFor = (m) => m['type'] == 'entry.set' ? 'rejected' : 'accepted';
      s.rejectCode = 'record_closed';
      await imi.setAnswer(rid, 'pre.soap', {'answer': was == 'yes' ? 'no' : 'yes'});
      expect((await imi.day(rid)).data['facts_hash'], isNot(serverFh)); // shown until the server answers
      await imi.syncNow();
      final after = await imi.day(rid);
      expect(after.data['values']['pre.soap#1'], {'answer': was});
      expect(after.data['values'], s.stateValues);
      expect(after.data['facts_hash'], serverFh);
      expect(after.data['refusedEntries']['pre.soap#1']['reason_code'], 'record_closed'); // still marked
      expect((await imi.notAccepted()).single['reason_code'], 'record_closed'); // and listed, to enter again
    });

    test('yes accepted, then no refused: the phone shows yes again (the live test case)', () async {
      final s = FakeServer();
      final (imi, rid) = await openWith(s, {});
      await imi.setAnswer(rid, 'pre.soap', true);
      await imi.syncNow();
      s.outcomeFor = (m) => m['type'] == 'entry.set' ? 'rejected' : 'accepted';
      s.rejectCode = 'record_closed';
      await imi.setAnswer(rid, 'pre.soap', false);
      await imi.syncNow();
      expect((await imi.day(rid)).data['values']['pre.soap#1'], {'answer': 'yes'});
      expect(s.stateValues['pre.soap#1'], {'answer': 'yes'});
    });

    test('a refused answer with no earlier answer is cleared', () async {
      final s = FakeServer()..outcomeFor = (m) => m['type'] == 'entry.set' ? 'rejected' : 'accepted';
      final (imi, rid) = await openWith(s, {});
      await imi.setAnswer(rid, 'pre.soap', 'maybe');
      await imi.syncNow();
      final after = await imi.day(rid);
      expect((after.data['values'] as Map).containsKey('pre.soap#1'), isFalse);
      expect(after.data['refusedEntries']['pre.soap#1']['reason_code'], 'bad_answer');
    });

    Future<void> expectCloseRefused(FakeServer s, ImiServicesImpl imi, String rid, String code) async {
      await expectLater(imi.closeDaySigned(rid, signaturePng: 'data:image/png;base64,x'),
          throwsA(isA<ImiException>().having((e) => e.code, 'code', code).having((e) => e.message, 'message', isNotEmpty)));
      final d = await imi.day(rid);
      expect(d.data['closed'], isNull);
      expect(d.data['waiting_to_send'], isEmpty);
      await imi.syncNow();
      expect(sentOf(s).where((m) => m['type'] == 'morning.close'), isEmpty);
    }

    test('close: no decision', () async {
      final s = FakeServer();
      final (imi, rid) = await openWith(s, complete);
      await expectCloseRefused(s, imi, rid, 'no_decision');
    });

    test('close: incomplete Morning', () async {
      final s = FakeServer();
      final (imi, rid) = await openWith(s, {});
      await imi.decide(rid, may: false, reasons: 'no water');
      await imi.syncNow();
      await expectCloseRefused(s, imi, rid, 'decision_incomplete');
    });

    test('close: decision out of date, then fine after deciding again', () async {
      final s = FakeServer();
      final (imi, rid) = await openWith(s, complete);
      await imi.decide(rid, may: true);
      await imi.syncNow();
      final was = complete['pre.soap#1']!['answer'];
      await imi.setAnswer(rid, 'pre.soap', {'answer': was == 'yes' ? 'no' : 'yes'});
      await imi.syncNow();
      expect((await imi.day(rid)).data['decision_stale'], isTrue);
      await expectCloseRefused(s, imi, rid, 'decision_out_of_date');
      await imi.decide(rid, may: false, reasons: 'soap');
      await imi.closeDaySigned(rid, signaturePng: 'data:image/png;base64,x');
      await imi.syncNow();
      expect(sentOf(s).where((m) => m['type'] == 'morning.close').length, 1);
    });
  });

  test('FakeServices runs the basic flow', () async {
    final f = FakeServices(delay: Duration.zero);
    await f.init();
    await f.signIn('Ethan', 'x');
    final d = await f.openDay(FakeServices.abattoirList[2].id, '2026-11-26');
    await f.setAnswer(d.recordId, 'pre.soap', true);
    expect((await f.day(d.recordId)).data['values']['pre.soap#1'], {'answer': 'yes'});
    expect(((await f.currentForm(d.abattoirId))!['items'] as List).length, 19);
  });
}
