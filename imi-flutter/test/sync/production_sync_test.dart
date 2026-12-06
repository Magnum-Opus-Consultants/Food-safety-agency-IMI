// Production in the real services (ImiServicesImpl) against a fake Django: the definition fetched at sign-in and kept for offline use,
// the set-up's tier and lines, the exact entry.set messages (payload {item_key, slot, data}; data null removes a row) through the same
// outbox as the Morning, refusals rolled back and said in plain words, the closed-day and "may NOT" guards, the vet's decision
// (vet.marked) and the merge of the server's picture. No network: http's MockClient. Invented data only.
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/fake_production.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/outbox.dart';
import 'package:imi_inspector/sync/seen.dart';
import 'package:imi_inspector/sync/store.dart';

const abA = 'aaaaaaaa-0000-4000-8000-00000000000a';
const date = '2026-11-26';

class ProdServer {
  final List<Map<String, dynamic>> messages = [];
  final List<http.BaseRequest> requests = [];
  bool online = true;
  String Function(Map m)? outcomeFor; // accepted by default
  String rejectCode = 'malformed';
  int seq = 10;
  Map<String, dynamic>? setupExtra; // merged into the abattoir of the set-up
  Map<String, dynamic> state = {};
  Map<String, dynamic> definition = rmProductionV1();

  MockClient client() => MockClient((req) async {
        requests.add(req);
        if (!online) throw http.ClientException('no signal');
        final path = req.url.path.replaceFirst('/api/v1/', '');
        http.Response j(Object o, [int s = 200]) => http.Response(jsonEncode(o), s, headers: {'content-type': 'application/json'});
        switch (path) {
          case 'auth/login':
            return j({
              'token': 'tok-ann', 'device_id': '11111111-2222-4333-8444-555555555555', 'person_id': 'p-ann', 'login_hint': 'ann',
              'display_name': 'ANN', 'roles': ['inspector'], 'assignments': [],
            });
          case 'auth/me':
            return j({'person_id': 'p-ann', 'display_name': 'ANN', 'roles': ['inspector'], 'assignments': []});
          case 'setup':
            return j({
              'abattoirs': [
                {
                  'abattoir_id': abA, 'code': 'PR-ALPHA', 'name': 'Alpha (invented)', 'species_group': 'red_meat', 'chiller_count': 2,
                  'tier': 'medium',
                  // an older server: lines without line_no (numbered in the set-up's order)
                  'lines': [
                    {'name': 'Cattle line', 'species': ['Cattle', 'Calves']},
                    {'name': 'Sheep line', 'species': ['Sheep', 'Goats']},
                  ],
                  ...?setupExtra,
                }
              ],
              'forms': {
                'RM-MORNING': {'version_no': 2, 'form_version_id': FakeServices.formVersionId},
                'RM-PRODUCTION': {'version_no': definition['version_no']},
              },
              'site_settings': {abA: {'pre.ster': 5, 'pre.hw': 5}},
            });
          case 'forms/RM-MORNING/current':
            return j(FakeServices.form());
          case 'production/definition':
            if (req.url.queryParameters['species_group'] != 'red_meat') return j({'detail': 'no such definition'}, 404);
            return j(definition);
          case 'phone/fsa-people':
            return j({
              'person_id': 'p-ann',
              'abattoirs': {
                abA: [
                  {'person_id': 'p-sam', 'display_name': 'Sam Vet (invented)', 'role': 'veterinarian'},
                  {'person_id': 'p-tom', 'display_name': 'Tom Inspector (invented)', 'role': 'inspector'},
                ]
              }
            });
          case 'sync':
            final b = jsonDecode(req.body) as Map<String, dynamic>;
            final results = <Map<String, dynamic>>[];
            for (final m in (b['messages'] as List).cast<Map>()) {
              messages.add(m.cast<String, dynamic>());
              final outcome = outcomeFor?.call(m) ?? 'accepted';
              results.add({
                'message_id': m['message_id'], 'outcome': outcome, 'reason_code': outcome == 'rejected' ? rejectCode : null,
                'received_at': '2026-11-26T07:00:00+02:00', 'warnings': [],
                if (m['type'] == 'entry.set' && outcome == 'accepted') 'chain_seq': ++seq,
              });
            }
            return j({'server_time': '2026-11-26T07:00:00+02:00', 'results': results});
          case 'me/notifications':
            return j({'notifications': []});
        }
        if (path.endsWith('/state')) return j({'values': {}, 'last_chain_seq': seq, 'value_seqs': {}, 'held_count': 0, ...state});
        return j({'detail': 'not found'}, 404);
      });
}

ImiServicesImpl make(ProdServer s, MemoryKvStore store) => ImiServicesImpl(
    api: ApiClient(client: s.client(), baseUrl: 'https://test.invalid'), store: store, autoSync: false, now: () => DateTime.utc(2026, 11, 26, 5));

Future<(ImiServicesImpl, String)> openWith(ProdServer s, [MemoryKvStore? store]) async {
  final imi = make(s, store ?? MemoryKvStore());
  await imi.init();
  await imi.signIn('ann', 'pw');
  final d = await imi.openDay(abA, date);
  await imi.syncNow();
  return (imi, d.recordId);
}

List<Map<String, dynamic>> prodMsgs(ProdServer s) => [
      for (final m in s.messages)
        if (m['type'] == 'vet.marked' || (m['type'] == 'entry.set' && (m['payload'] as Map)['item_key'].toString().startsWith('prod.'))) m
    ];

void main() {
  test('sign-in fetches the production definition (Bearer, species group) and keeps it: offline after one sync; tier and lines', () async {
    final s = ProdServer();
    final store = MemoryKvStore();
    final imi = make(s, store);
    await imi.init();
    expect(await imi.productionDefinition(abA), isNull, reason: 'nothing before the first sign-in');
    await imi.signIn('ann', 'pw');
    final req = s.requests.firstWhere((r) => r.url.path.endsWith('production/definition'));
    expect(req.url.queryParameters, {'species_group': 'red_meat'});
    expect(req.headers['Authorization'], 'Bearer tok-ann');
    expect((await imi.productionDefinition(abA))!['code'], 'RM-PRODUCTION');

    // A new start of the app with no signal: the definition is still there.
    s.online = false;
    final again = make(s, store);
    await again.init();
    final def = await again.productionDefinition(abA);
    expect((def!['conditions'] as Map)['items'], hasLength(49));
    final setup = await again.productionSetup(abA);
    expect(setup!['tier'], 'medium');
    expect([for (final l in setup['lines'] as List) '${l['line_no']}:${l['name']}'], ['1:Cattle line', '2:Sheep line']);
  });

  test('a definition the server cannot give never fails the sign-in; a newer version named by the set-up is fetched later', () async {
    final s = ProdServer()..definition = {'detail': 'x', 'version_no': 1};
    var clock = DateTime.utc(2026, 11, 26, 5);
    final imi = ImiServicesImpl(
        api: ApiClient(client: s.client(), baseUrl: 'https://test.invalid'), store: MemoryKvStore(), autoSync: false, now: () => clock);
    await imi.init();
    await imi.signIn('ann', 'pw');
    expect(imi.session, isNotNull);
    expect(await imi.productionDefinition(abA), isNull);
    // Later, with signal: the profile refresh after a sync (at most every 5 minutes) fetches the definition still missing.
    s.definition = rmProductionV1();
    clock = clock.add(const Duration(minutes: 6));
    await imi.openDay(abA, date);
    await imi.syncNow();
    for (var i = 0; i < 50 && await imi.productionDefinition(abA) == null; i++) {
      await Future<void>.delayed(const Duration(milliseconds: 10));
    }
    expect((await imi.productionDefinition(abA))?['version_no'], 1);
  });

  test('the exact messages: entry.set {item_key, slot, data} per item key; data null removes; kept in day.prod, not in the Morning values',
      () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    Future<void> set(String k, int slot, Map<String, dynamic>? data) => imi.setProduction(rid, k, slot, data);
    await set('prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
    await set('prod.carcass_condemnation', 1, {'line': 1, 'species': 'Cattle', 'condition': 'Cysticercosis', 'number': 2});
    await set('prod.carcass_condemnation', 2, {'line': 2, 'species': 'Sheep', 'none': true});
    await set('prod.offal_condemnation', 1, {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 3});
    await set('prod.scheduled_check', 101, {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84.5});
    await set('prod.post_mortem_done', 1, {'line': 1, 'answer': 'yes'});
    await set('prod.stun_to_bleed', 1, {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'});
    await set('prod.bleeding', 1, {'species': 'Cattle', 'value': 7.5, 'unit': 'minutes'});
    await set('prod.detained', 1, {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Lesions in the liver'});
    await set('prod.notifiable', 1, {'status': 'suspected', 'disease': 'Brucellosis'});
    await set('prod.complete', 1, {'done': true});
    await set('prod.carcass_condemnation', 2, null);
    final local = await imi.day(rid);
    expect((local.data['prod'] as Map).length, 10);
    expect((local.data['values'] as Map).keys.where((k) => k.toString().startsWith('prod.')), isEmpty);
    await imi.syncNow();

    final sent = prodMsgs(s);
    expect(sent.length, 12);
    for (final m in sent) {
      expect((m['payload'] as Map).keys.toSet(), {'item_key', 'slot', 'data'}, reason: 'the payload shape of the spec');
      expect(m['type'], 'entry.set');
    }
    final payloads = [for (final m in sent) m['payload']];
    expect(payloads, containsAll([
      {'item_key': 'prod.count', 'slot': 101, 'data': {'line': 1, 'species': 'Cattle', 'head': 12}},
      {'item_key': 'prod.carcass_condemnation', 'slot': 1, 'data': {'line': 1, 'species': 'Cattle', 'condition': 'Cysticercosis', 'number': 2}},
      {'item_key': 'prod.carcass_condemnation', 'slot': 2, 'data': {'line': 2, 'species': 'Sheep', 'none': true}},
      {'item_key': 'prod.offal_condemnation', 'slot': 1, 'data': {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 3}},
      {'item_key': 'prod.scheduled_check', 'slot': 101, 'data': {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84.5}},
      {'item_key': 'prod.post_mortem_done', 'slot': 1, 'data': {'line': 1, 'answer': 'yes'}},
      {'item_key': 'prod.stun_to_bleed', 'slot': 1, 'data': {'species': 'Cattle', 'seconds': 61.24, 'source': 'timer'}},
      {'item_key': 'prod.bleeding', 'slot': 1, 'data': {'species': 'Cattle', 'value': 7.5, 'unit': 'minutes'}},
      {'item_key': 'prod.detained', 'slot': 1, 'data': {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Lesions in the liver'}},
      {'item_key': 'prod.notifiable', 'slot': 1, 'data': {'status': 'suspected', 'disease': 'Brucellosis'}},
      {'item_key': 'prod.complete', 'slot': 1, 'data': {'done': true}},
      {'item_key': 'prod.carcass_condemnation', 'slot': 2, 'data': null},
    ]));
    // The removal follows the row it removes (the latest message per item and slot wins).
    final i2 = payloads.indexWhere((p) => p['item_key'] == 'prod.carcass_condemnation' && p['slot'] == 2 && p['data'] != null);
    final r2 = payloads.indexWhere((p) => p['item_key'] == 'prod.carcass_condemnation' && p['slot'] == 2 && p['data'] == null);
    expect(r2, greaterThan(i2));
    // The JSON on the wire: numbers are numbers, decimals with a dot.
    final wireText = jsonEncode(sent.firstWhere((m) => m['payload']['item_key'] == 'prod.stun_to_bleed'));
    expect(wireText, contains('"seconds":61.24'));
    expect(sent.firstWhere((m) => m['payload']['item_key'] == 'prod.notifiable')['urgent'], isTrue);
    expect(sent.firstWhere((m) => m['payload']['item_key'] == 'prod.count')['urgent'], isFalse);
    final after = await imi.day(rid);
    expect(after.data['waiting_to_send'], isEmpty);
    expect((after.data['accepted'] as Map)['prod.count#101']['v'], {'line': 1, 'species': 'Cattle', 'head': 12});
  });

  test('a refused production entry goes back to the last accepted one (or goes) and is listed in plain words', () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    await imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
    await imi.syncNow();
    s.outcomeFor = (m) => m['type'] == 'entry.set' ? 'rejected' : 'accepted';
    s.rejectCode = 'malformed';
    await imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 999999});
    await imi.setProduction(rid, 'prod.stun_to_bleed', 1, {'species': 'Cattle', 'seconds': 700, 'source': 'typed'});
    await imi.syncNow();
    final d = await imi.day(rid);
    expect((d.data['prod'] as Map)['prod.count#101'], {'line': 1, 'species': 'Cattle', 'head': 12}, reason: 'back to the accepted count');
    expect((d.data['prod'] as Map).containsKey('prod.stun_to_bleed#1'), isFalse, reason: 'never accepted: gone');
    expect((d.data['refusedEntries'] as Map)['prod.count#101']['reason_code'], 'malformed');
    final na = await imi.notAccepted();
    expect(na.map((n) => n['sentence']), containsAll([
      'This head count was NOT accepted by FSA. It is too long or not in the right form. Type it again, shorter.',
      'This stun-to-bleed sample was NOT accepted by FSA. It is too long or not in the right form. Type it again, shorter.',
    ]));
    // instruction_active and record_closed in the Morning's own words
    expect(refusalSentence('entry.set', 'instruction_active', reasonText['instruction_active'], itemKey: 'prod.count'),
        'This head count was NOT accepted by FSA. Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.');
    expect(refusalSentence('entry.set', 'record_closed', reasonText['record_closed'], itemKey: 'prod.detained'),
        'This detained carcass was NOT accepted by FSA. This day is closed. Ask the regional manager for a correction.');
  });

  test('"may NOT commence" and a closed day: refused at once, nothing queued', () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    await imi.decide(rid, may: false, reasons: 'No water');
    await expectLater(imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 1}),
        throwsA(isA<ImiException>().having((e) => e.code, 'code', 'instruction_active')));
    await imi.syncNow();
    expect(prodMsgs(s), isEmpty);
    final d = await imi.day(rid);
    expect(d.data['prod'], isNull);
    expect(() => imi.setProduction(rid, 'pre.soap', 1, {}), throwsA(isA<ImiException>()));
  });

  test("the vet's decision: vet.marked names the detained carcass by the message that sent it; kept until the server lists it; a refusal is marked",
      () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    await imi.setProduction(rid, 'prod.detained', 1, {'carcass_no': '112', 'species': 'Cattle', 'reason': 'Liver'});
    final detMsg = ((await imi.day(rid)).data['prodMsg'] as Map)['prod.detained#1'];
    expect(detMsg, isA<String>());
    await imi.send(rid, 'vet.marked', {
      'detention_message_id': detMsg, 'vet_id': 'p-sam', 'mode': 'inspector_for_vet', 'paper_signed': true, 'outcome': 'passed',
    });
    var d = await imi.day(rid);
    expect((d.data['vetMarks'] as Map)[detMsg]['outcome'], 'passed');
    await imi.syncNow();
    final vm = prodMsgs(s).last;
    expect(vm['type'], 'vet.marked');
    expect(vm['payload'], {'detention_message_id': detMsg, 'vet_id': 'p-sam', 'mode': 'inspector_for_vet', 'paper_signed': true, 'outcome': 'passed'});
    final order = prodMsgs(s).map((m) => m['type']).toList();
    expect(order.indexOf('entry.set'), lessThan(order.indexOf('vet.marked')), reason: 'the detention reaches FSA before its decision');

    // Refused (e.g. the vet is not on the list): marked on the day and listed.
    s.outcomeFor = (m) => m['type'] == 'vet.marked' ? 'rejected' : 'accepted';
    s.rejectCode = 'not_a_vet';
    await imi.send(rid, 'vet.marked', {
      'detention_message_id': detMsg, 'vet_id': 'p-tom', 'mode': 'inspector_for_vet', 'paper_signed': false, 'outcome': 'condemned',
    });
    await imi.syncNow();
    d = await imi.day(rid);
    expect((d.data['vetMarks'] as Map)[detMsg]['refused'], 'not_a_vet');
    expect((await imi.notAccepted()).last['sentence'],
        "The vet's decision on the detained carcass was NOT accepted by FSA. That vet is not on the vet list of this abattoir. Pick the vet from the list.");
  });

  test("vets: the set-up's vet list when the server gives it (with and without a login), else the vets of the FSA people list", () async {
    var s = ProdServer();
    var (imi, _) = await openWith(s);
    expect(await imi.vets(abA), [{'person_id': 'p-sam', 'display_name': 'Sam Vet (invented)'}]);
    s = ProdServer()
      ..setupExtra = {
        'vets': [
          {'person_id': 'p-sam', 'display_name': 'Sam Vet (invented)', 'has_login': true},
          {'person_id': 'p-lee', 'display_name': 'Lee Vet, no login (invented)', 'has_login': false},
        ]
      };
    (imi, _) = await openWith(s);
    expect(await imi.vets(abA), [
      {'person_id': 'p-sam', 'display_name': 'Sam Vet (invented)', 'has_login': true},
      {'person_id': 'p-lee', 'display_name': 'Lee Vet, no login (invented)', 'has_login': false},
    ]);
  });

  test("the server's picture: its production entries are merged into day.prod; Production keys never reach the Morning's values", () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    await imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
    await imi.setProduction(rid, 'prod.count', 102, {'line': 1, 'species': 'Calves', 'head': 2});
    await imi.syncNow();
    // Another phone changed the cattle count, removed the calves count and added a bleeding sample; the website lists them all.
    s.state = {
      'values': {'pre.soap#1': {'answer': 'yes'}, 'prod.count#101': {'data': {'line': 1, 'species': 'Cattle', 'head': 14}}},
      'value_seqs': {'pre.soap#1': 3},
      'production_values': {
        'prod.count#101': {'line': 1, 'species': 'Cattle', 'head': 14},
        'prod.bleeding#1': {'species': 'Cattle', 'value': 9, 'unit': 'minutes'},
      },
    };
    await imi.syncNow();
    final d = await imi.day(rid);
    expect(d.data['prod'], {
      'prod.count#101': {'line': 1, 'species': 'Cattle', 'head': 14},
      'prod.bleeding#1': {'species': 'Cattle', 'value': 9, 'unit': 'minutes'},
    });
    expect(d.data['values'], {'pre.soap#1': {'answer': 'yes'}});
    expect((d.data['server'] as Map)['values'], {'pre.soap#1': {'answer': 'yes'}});
  });

  test("the server's record state as it is built: production.values is a LIST of rows {item_key, slot, data}; all are merged, a row "
      'it no longer lists is gone', () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    await imi.setProduction(rid, 'prod.count', 101, {'line': 1, 'species': 'Cattle', 'head': 12});
    await imi.setProduction(rid, 'prod.count', 102, {'line': 1, 'species': 'Calves', 'head': 2});
    await imi.syncNow();
    s.state = {
      'production': {
        'state': 'in_progress',
        'values': [
          {'item_key': 'prod.count', 'slot': 101, 'data': {'line': 1, 'species': 'Cattle', 'head': 30}},
          {'item_key': 'prod.stun_to_bleed', 'slot': 1, 'data': {'species': 'Cattle', 'seconds': 75.25, 'source': 'timer'}},
          {'item_key': 'prod.detained', 'slot': 1, 'data': {'carcass_no': 'C-1', 'species': 'Cattle', 'reason': 'Abscess (invented)'}},
        ],
      },
    };
    await imi.syncNow();
    expect((await imi.day(rid)).data['prod'], {
      'prod.count#101': {'line': 1, 'species': 'Cattle', 'head': 30},
      'prod.stun_to_bleed#1': {'species': 'Cattle', 'seconds': 75.25, 'source': 'timer'},
      'prod.detained#1': {'carcass_no': 'C-1', 'species': 'Cattle', 'reason': 'Abscess (invented)'},
    });
    expect(prodValuesComplete({'production': {'values': <dynamic>[]}}), isTrue);
    expect(prodValuesOf({'production': {'values': <dynamic>[]}}), isEmpty, reason: 'an empty list: the server holds no rows (all removed)');
  });

  test('another phone\'s "No carcasses condemned today" (the summary\'s none_slot) is shown, can be undone, and goes when undone elsewhere',
      () async {
    final s = ProdServer();
    final (imi, rid) = await openWith(s);
    s.state = {
      'production': {
        'lines': [
          {
            'line_no': 2,
            'species': [
              {'species': 'Sheep', 'head': 60, 'carcass': {'number': 0, 'none_slot': 7}, 'offal': {'number': 0}},
              {'species': 'Goats', 'head': 4, 'offal_none_slot': 9},
            ],
          },
        ],
      },
    };
    await imi.syncNow();
    var d = await imi.day(rid);
    expect(d.data['prod'], {
      'prod.carcass_condemnation#7': {'line': 2, 'species': 'Sheep', 'none': true},
      'prod.offal_condemnation#9': {'line': 2, 'species': 'Goats', 'none': true},
    });
    // Undone here: data null on that row.
    await imi.setProduction(rid, 'prod.carcass_condemnation', 7, null);
    await imi.syncNow();
    expect(prodMsgs(s).last['payload'], {'item_key': 'prod.carcass_condemnation', 'slot': 7, 'data': null});
    // Undone elsewhere: the summary no longer names the goats' row.
    s.state = {'production': {'lines': <dynamic>[]}};
    await imi.syncNow();
    d = await imi.day(rid);
    expect(d.data['prod'], isEmpty);
    expect(prodNoneSlotsOf({'values': {}}), isNull, reason: 'no summary: nothing changes');
  });

  test('outbox and seen: urgency of a Production notifiable, the answer of a Production payload, the roll-back', () {
    Map<String, dynamic> m(Map<String, dynamic> p) => {'type': 'entry.set', 'payload': p};
    expect(isUrgent(m({'item_key': 'prod.notifiable', 'slot': 1, 'data': {'status': 'confirmed', 'disease': 'Tuberculosis'}})), isTrue);
    expect(isUrgent(m({'item_key': 'prod.notifiable', 'slot': 1, 'data': {'status': 'none', 'disease': ''}})), isFalse);
    expect(isUrgent(m({'item_key': 'prod.count', 'slot': 101, 'data': {'head': 1}})), isFalse);
    expect(answerOf({'item_key': 'prod.count', 'slot': 101, 'data': {'head': 3}}), {'head': 3});
    expect(answerOf({'item_key': 'prod.count', 'slot': 101, 'data': null}), isNull);
    expect(answerOf({'item_key': 'pre.soap', 'slot': 1, 'answer': 'yes'}), {'answer': 'yes'});
    final day = <String, dynamic>{
      'prod': {'prod.count#101': {'head': 99}},
      'accepted': {'prod.count#101': {'seq': 4, 'v': {'head': 3}}},
    };
    expect(prodRollBack(day, 'prod.count#101')['prod'], {'prod.count#101': {'head': 3}});
    expect(prodRollBack({'prod': {'prod.bleeding#1': {}}}, 'prod.bleeding#1')['prod'], isEmpty);
    final u = undoRefused(day, [{'type': 'entry.set', 'message_id': 'x', 'item_key': 'prod.count', 'slot': 101, 'reason_code': 'malformed'}])!;
    expect(u['prod'], {'prod.count#101': {'head': 3}});
    expect(u['values'], isNull, reason: "the Morning's values are not touched");
  });
}
