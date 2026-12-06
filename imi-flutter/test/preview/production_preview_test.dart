// PRODUCTION, end to end: the app's real data layer (ImiServicesImpl + lib/rules/production_rules) against the server PREVIEW
// (a throwaway copy of the test site's database on the droplet, 127.0.0.1:3515, reached through `ssh -L 3515:127.0.0.1:3515`).
// NEVER against the live site: the test refuses to run unless IMI_BASE_URL is exactly the preview address.
//   PREVIEW=1 IMI_BASE_URL=http://127.0.0.1:3515 IMI_PREVIEW_LOGIN=demo2 IMI_PREVIEW_PW=... flutter test test/preview
// The password comes from the environment only (never in the source, a file or the output).
@Timeout(Duration(minutes: 10))
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as rules;
import 'package:imi_inspector/rules/production_rules.dart' as pr;
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/outbox.dart' show reasonText;
import 'package:imi_inspector/sync/store.dart';

import '../e2e/helpers.dart';

const previewUrl = 'http://127.0.0.1:3515';
final base = Platform.environment['IMI_BASE_URL'];
final login = Platform.environment['IMI_PREVIEW_LOGIN'] ?? 'demo2';
final password = Platform.environment['IMI_PREVIEW_PW'] ?? '';
final skip = Platform.environment['PREVIEW'] == '1' && base == previewUrl && password.isNotEmpty
    ? false
    : 'preview only: set PREVIEW=1, IMI_BASE_URL=$previewUrl and IMI_PREVIEW_PW';

final _sa = DateTime.now().toUtc().add(const Duration(hours: 2));
final tag = '${_sa.hour.toString().padLeft(2, '0')}${_sa.minute.toString().padLeft(2, '0')}${_sa.second.toString().padLeft(2, '0')}';
String shiftName(String s) => 'PROD $s $tag';
final today = saDate(DateTime.now());
const rulesImpl = rules.MorningRulesImpl();

/// A sentence a person can read: no reason codes, no JSON, no HTTP numbers.
void expectPlain(String s, {String? why}) {
  expect(s.trim(), isNotEmpty, reason: why);
  expect(s, isNot(matches(RegExp(r'\b[a-z]+_[a-z_]+\b'))), reason: 'reason code shown: "$s" ${why ?? ''}');
  expect(s, isNot(contains('{')), reason: 'JSON shown: "$s"');
  expect(s, isNot(matches(RegExp(r'\b(400|401|403|422|500)\b'))), reason: 'HTTP status shown: "$s"');
}

late TestTransport net;
late ImiServicesImpl imi;
late AbattoirRef alpha, bravo, charlie;
late pr.ProductionDef def;

Future<String> token(ImiServicesImpl s) async => ((await s.store.get('auth')) as Map)['token'] as String;

Future<Map<String, dynamic>> serverState(String rid, [ImiServicesImpl? s]) async {
  final p = s ?? imi;
  final r = await p.api.recordState(await token(p), rid);
  expect(r.status, 200, reason: 'records/$rid/state');
  return r.map;
}

Future<Map<String, dynamic>> serverProd(String rid) async => ((await serverState(rid))['production'] as Map).cast<String, dynamic>();

Future<int> pending(ImiServicesImpl s) async {
  final o = await s.store.get('outbox');
  return o is Map && o['items'] is List ? (o['items'] as List).length : 0;
}

Future<void> syncAll(ImiServicesImpl s) async {
  for (var i = 0; i < 8; i++) {
    await s.syncNow();
    if (await pending(s) == 0) return;
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
}

String refusals(List<Map<String, dynamic>> na) =>
    na.map((n) => '${(n['message'] as Map)['type']} ${((n['message'] as Map)['payload'] as Map?)?['item_key'] ?? ''}=${n['reason_code']}').join(', ');

Future<void> expectNothingRefused([String? what]) async {
  final na = await imi.notAccepted();
  expect(na, isEmpty, reason: 'refused ${what ?? ''}: ${refusals(na)}');
}

/// Opens a shift, answers every Morning item validly and records MAY (as test/e2e does).
Future<String> dayWithMay(AbattoirRef ab, String shift) async {
  final d = await imi.openShift(ab.id, today, shiftName(shift));
  final rid = d.recordId;
  await syncAll(imi);
  final form = (await imi.formFor(rid))!;
  final day = await imi.day(rid);
  final answers = validMorningAnswers(form, (day.data['chillers'] as num).toInt(), form['settings'] as Map?);
  for (final e in answers.entries) {
    await imi.setAnswer(rid, e.key, e.value);
  }
  await syncAll(imi);
  final ds = rulesImpl.decisionState(form, (await imi.day(rid)).data);
  expect(ds['mayEnabled'], isTrue, reason: 'still missing: ${ds['still_missing']}');
  await imi.decide(rid, may: true, reasons: '');
  await syncAll(imi);
  await expectNothingRefused('Morning of $shift');
  return rid;
}

String speciesCode(String label) => def.species.firstWhere((s) => s.label == label || s.short == label).code;
int sp(String label) => def.speciesIndex(speciesCode(label));

void main() {
  late String ridMain;

  setUpAll(() async {
    if (skip != false) return;
    expect(base, previewUrl, reason: 'never the live site');
    net = TestTransport();
    imi = ImiServicesImpl(api: ApiClient(client: net, baseUrl: base), store: MemoryKvStore(), autoSync: false);
    await imi.init();
  });

  tearDownAll(() async {
    if (skip != false) return;
    final reused = net.results.where((r) => r['reason_code'] == 'message_id_reused').toList();
    // ignore: avoid_print
    print('sync calls: ${net.syncs.length}, results: ${net.results.length}, message_id_reused: ${reused.length}; run tag $tag');
    await imi.signOut();
    await imi.dispose();
    expect(reused, isEmpty);
  });

  test('1. sign-in brings the Production set-up (tier, lines, vets) and the definition, kept for offline use', () async {
    final s = await imi.signIn(login, password);
    expect(s.roles, contains('inspector'));
    final abs = await imi.abattoirs();
    AbattoirRef by(String name) => abs.firstWhere((a) => a.name.contains(name));
    alpha = by('Alpha');
    bravo = by('Bravo');
    charlie = by('Charlie');

    final raw = await imi.productionDefinition(alpha.id);
    expect(raw, isNotNull, reason: 'the definition is fetched at sign-in');
    def = pr.ProductionDef.parse(raw)!;
    expect(def.code, 'RM-PRODUCTION');
    expect(def.versionNo, 1);
    expect(def.species.map((x) => x.label), ['Cattle', 'Calves', 'Horses', 'Sheep', 'Goats', 'Pigs (porkers)']);
    expect(def.conditions.length, 49);
    expect(def.offalItems.length, 11);
    expect(def.checksFor('low'), isEmpty);
    expect(def.checksFor('medium').map((c) => c.id), ['ster1', 'bone1', 'ster2', 'bone2']);
    expect(def.checksFor('high').map((c) => c.id), ['ster', 'bone', 'thermo', 'disp']);
    expect(def.stunMax, 60);
    expect(def.notifiableTrigger, containsAll(['Tuberculosis', 'Brucellosis']));

    final su = pr.ProdSetup.parse(await imi.productionSetup(alpha.id));
    expect(su.tier, 'medium');
    expect(su.lines.map((l) => l.lineNo), [1]);
    expect(pr.ProdSetup.parse(await imi.productionSetup(charlie.id)).tier, 'low');
    final vets = await imi.vets(alpha.id);
    expect(vets, isNotEmpty, reason: 'set-up gives the abattoir\'s vets');
    // ignore: avoid_print
    print('signed in as ${s.displayName}; Alpha line 1 species ${su.lines.first.species}; ${vets.length} vet(s) at Alpha; run tag $tag');
  }, skip: skip);

  test('2. a full Production day at a medium-tier abattoir: every item accepted, the server\'s summary equals the phone\'s', () async {
    ridMain = await dayWithMay(alpha, 'main');
    final cattle = speciesCode('Cattle'), sheep = speciesCode('Sheep');
    final plain = def.conditions.firstWhere((c) => !def.notifiableTrigger.contains(c));

    await imi.setProduction(ridMain, pr.kCount, pr.countSlot(1, sp('Cattle')), {'line': 1, 'species': cattle, 'head': 30});
    await imi.setProduction(ridMain, pr.kCount, pr.countSlot(1, sp('Sheep')), {'line': 1, 'species': sheep, 'head': 60});
    await imi.setProduction(ridMain, pr.kCarcass, 1, {'line': 1, 'species': cattle, 'condition': plain, 'number': 2});
    await imi.setProduction(ridMain, pr.kCarcass, 2, {'line': 1, 'species': sheep, 'none': true});
    await imi.setProduction(ridMain, pr.kOffal, 1, {'line': 1, 'species': cattle, 'item': def.offalItems.first, 'condition': plain, 'number': 3});
    await imi.setProduction(ridMain, pr.kOffal, 2, {'line': 1, 'species': sheep, 'none': true});
    final checks = def.checksFor('medium');
    for (var i = 0; i < checks.length; i++) {
      await imi.setProduction(ridMain, pr.kCheck, pr.checkSlot(1, i + 1),
          {'line': 1, 'check': checks[i].id, 'ok': 'yes', 'value': checks[i].unit.isEmpty ? null : 84.5});
    }
    await imi.setProduction(ridMain, pr.kStun, 1, {'species': cattle, 'seconds': 75.25, 'source': 'timer'});
    await imi.setProduction(ridMain, pr.kStun, 2, {'species': sheep, 'seconds': 30, 'source': 'typed'});
    await imi.setProduction(ridMain, pr.kBleed, 1, {'species': cattle, 'value': 5, 'unit': def.bleedUnit});
    await imi.setProduction(ridMain, pr.kBleed, 2, {'species': sheep, 'value': 7, 'unit': def.bleedUnit});
    await imi.setProduction(ridMain, pr.kDetained, 1, {'carcass_no': 'C-101', 'species': cattle, 'reason': 'Abscess on the left shoulder, held for the vet'});
    await imi.setProduction(ridMain, pr.kProdNotifiable, 1, {'status': 'none', 'disease': ''});
    await syncAll(imi);
    await expectNothingRefused('Production entries');

    // Flags came back on the accepted entries.
    final flags = net.results.expand((r) => ((r['flags'] as List?) ?? const []).map((f) => f is Map ? f['code'] ?? f['flag'] ?? '$f' : '$f')).toSet();
    expect(flags.join(' '), allOf(contains('over_limit'), contains('below_minimum')), reason: 'flags: $flags');

    final p = await serverProd(ridMain);
    expect(p['state'], 'in_progress');
    final line = (p['lines'] as List).cast<Map>().single;
    expect(line['head_by_species'], containsPair(cattle, 30));
    expect(line['head_by_species'], containsPair(sheep, 60));
    final totals = (p['totals'] as Map);
    // ignore: avoid_print
    print('server totals: $totals');
    expect((p['detained'] as Map)['open'], 1);
    expect((p['stun_to_bleed'] as List).length, 2);
    expect((p['bleeding'] as List).length, 2);

    // The phone's own reading of the same entries (what the screens show).
    final local = (await imi.day(ridMain)).data;
    final entries = pr.ProdEntries.of(local['prod'] as Map?);
    final setup = pr.ProdSetup.parse(await imi.productionSetup(alpha.id));
    final st = pr.speciesTotals(def, setup, entries);
    expect(st.firstWhere((t) => t.species == cattle).head, 30);
    expect(st.firstWhere((t) => t.species == sheep).units, 10, reason: '60 sheep = 10 units');
    final issues = pr.productionIssues(def: def, setup: setup, entries: entries, now: DateTime.now());
    expect(issues, isEmpty, reason: 'phone issues: $issues');
    expect(p['issues'], isEmpty, reason: 'server issues: ${p['issues']}');

    // The server keeps exactly what the phone sent (production.values), row for row.
    final values = {for (final v in (p['values'] as List).cast<Map>()) '${v['item_key']}#${v['slot']}': v['data']};
    expect(values.keys.toSet(), (local['prod'] as Map).keys.toSet());
  }, skip: skip);

  test('3. the vet\'s decision on the detained carcass (entered by the inspector for the vet) is accepted', () async {
    final local = (await imi.day(ridMain)).data;
    final detMsg = (local['prodMsg'] as Map)['${pr.kDetained}#1'];
    final vet = (await imi.vets(alpha.id)).first;
    await imi.send(ridMain, 'vet.marked', {
      'detention_message_id': detMsg,
      'vet_id': vet['person_id'],
      'mode': 'inspector_for_vet',
      'paper_signed': true,
      'outcome': 'condemned',
      'reason': 'Generalised abscesses',
    });
    await syncAll(imi);
    await expectNothingRefused('vet.marked');
    final p = await serverProd(ridMain);
    expect((p['detained'] as Map)['open'], 0);
    expect((p['detained'] as Map)['decided'], 1);
  }, skip: skip);

  test('4. a second phone with the same login sees the same Production day (the server\'s values merged in)', () async {
    final imi2 = ImiServicesImpl(api: ApiClient(baseUrl: base), store: MemoryKvStore(), autoSync: false);
    await imi2.init();
    try {
      await imi2.signIn(login, password);
      final open = await imi2.openDays();
      final od = open.firstWhere((d) => (d['record_id'] ?? d['id']).toString() == ridMain, orElse: () => const {});
      expect(od, isNotEmpty, reason: 'the day is listed as open on the second phone');
      await imi2.joinDay(od);
      await syncAll(imi2);
      final mine = ((await imi.day(ridMain)).data['prod'] as Map);
      final theirs = ((await imi2.day(ridMain)).data['prod'] as Map?) ?? const {};
      expect(theirs.keys.toSet(), mine.keys.toSet());
      expect(theirs['${pr.kCount}#${pr.countSlot(1, sp('Cattle'))}'], mine['${pr.kCount}#${pr.countSlot(1, sp('Cattle'))}']);
      expect(await imi2.notAccepted(), isEmpty);
    } finally {
      await imi2.signOut();
      await imi2.dispose();
    }
  }, skip: skip);

  test('5. Production complete, then End of day: after the close Production is refused at once, the vet\'s lines still go in', () async {
    await imi.setProduction(ridMain, pr.kComplete, 1, {'done': true});
    await syncAll(imi);
    await expectNothingRefused('prod.complete');
    final p = await serverProd(ridMain);
    expect((p['complete'] as Map)['done'], isTrue);
    expect(p['state'], 'done');

    await imi.closeDaySigned(ridMain, signaturePng: signaturePngDataUrl(), otherIssues: 'Production preview test');
    await syncAll(imi);
    await expectNothingRefused('morning.close');
    expect((await serverState(ridMain))['closed'], isTrue);

    await expectLater(
      imi.setProduction(ridMain, pr.kCount, pr.countSlot(1, sp('Cattle')), {'line': 1, 'species': speciesCode('Cattle'), 'head': 31}),
      throwsA(isA<ImiException>().having((e) => e.code, 'code', 'record_closed')
          .having((e) => e.message, 'message', predicate<String>((s) { expectPlain(s); return true; }))),
    );
    expect(await pending(imi), 0, reason: 'nothing queued for a closed day');

    // R30: the vet's lines flow in after the close.
    final detMsg = ((await imi.day(ridMain)).data['prodMsg'] as Map)['${pr.kDetained}#1'];
    final vet = (await imi.vets(alpha.id)).first;
    await imi.send(ridMain, 'vet.marked', {
      'detention_message_id': detMsg, 'vet_id': vet['person_id'], 'mode': 'inspector_for_vet', 'paper_signed': true,
      'outcome': 'partially_condemned', 'portion': 'Left forequarter', 'reason': 'Abscesses limited to the shoulder',
    });
    await syncAll(imi);
    await expectNothingRefused('vet.marked after the close');
  }, skip: skip);

  test('6. "may NOT commence" locks Production at once; MAY again lifts it', () async {
    final d = await imi.openShift(bravo.id, today, shiftName('stop'));
    final rid = d.recordId;
    await syncAll(imi);
    await imi.decide(rid, may: false, reasons: 'Hand-wash water below 40 °C (preview test)');
    await syncAll(imi);
    await expectNothingRefused('MAY NOT');
    await expectLater(
      imi.setProduction(rid, pr.kCount, pr.countSlot(1, sp('Cattle')), {'line': 1, 'species': speciesCode('Cattle'), 'head': 5}),
      throwsA(isA<ImiException>().having((e) => e.code, 'code', 'instruction_active')),
    );
    expect(await pending(imi), 0);
  }, skip: skip);

  test('7. a carcass condemned for a trigger disease raises the notifiable alert by itself', () async {
    final rid = await dayWithMay(bravo, 'notifiable');
    final cattle = speciesCode('Cattle');
    await imi.setProduction(rid, pr.kCount, pr.countSlot(1, sp('Cattle')), {'line': 1, 'species': cattle, 'head': 10});
    await imi.setProduction(rid, pr.kCarcass, 1, {'line': 1, 'species': cattle, 'condition': 'Tuberculosis', 'number': 1});
    await syncAll(imi);
    await expectNothingRefused('trigger condemnation');
    final n = (await serverProd(rid))['notifiable'] as Map;
    // ignore: avoid_print
    print('notifiable: $n');
    expect(n['raised'] == true || (n['from_condemnations'] is List && (n['from_condemnations'] as List).isNotEmpty), isTrue);
    final local = pr.triggerCondemnations(def, pr.ProdEntries.of((await imi.day(rid)).data['prod'] as Map?));
    expect(local.length, 1, reason: 'the phone names the same condemnation');
  }, skip: skip);

  test('8. low tier: the post-mortem answer goes in; wrong data is refused by the server and shown in plain words', () async {
    final rid = await dayWithMay(charlie, 'refusals');
    final cattle = speciesCode('Cattle');
    await imi.setProduction(rid, pr.kCount, pr.countSlot(1, sp('Cattle')), {'line': 1, 'species': cattle, 'head': 12});
    await imi.setProduction(rid, pr.kPostMortem, 1, {'line': 1, 'answer': 'yes'});
    await syncAll(imi);
    await expectNothingRefused('low tier');

    await imi.clearNotAccepted();
    await imi.setProduction(rid, pr.kCheck, pr.checkSlot(1, 1), {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84.0}); // no checks at low tier
    await imi.setProduction(rid, pr.kStun, 1, {'species': cattle, 'seconds': 70.125, 'source': 'typed'});                // 3 decimals
    await imi.setProduction(rid, pr.kDetained, 1, {'carcass_no': 'C-7', 'species': cattle, 'reason': '  '});            // blank reason
    await imi.setProduction(rid, pr.kCount, 99, {'line': 1, 'species': cattle, 'head': 1});                             // wrong slot
    await imi.setProduction(rid, 'prod.shift', 1, {'value': 'Shift 1'});                                                  // retired key
    await syncAll(imi);
    final na = await imi.notAccepted();
    final codes = {for (final n in na) ((n['message'] as Map)['payload'] as Map)['item_key']: n['reason_code']};
    // ignore: avoid_print
    print('refused: $codes');
    expect(codes[pr.kCheck], 'bad_answer');
    expect(codes[pr.kStun], 'too_many_decimals');
    expect(codes[pr.kDetained], 'reasons_required');
    expect(codes[pr.kCount], 'bad_slot');
    expect(codes['prod.shift'], 'unknown_item');
    for (final c in codes.values) {
      expect(reasonText[c], isNotNull, reason: 'no plain words for $c');
      expectPlain(reasonText[c]!, why: c.toString());
    }
    // The good rows are untouched by the refusals.
    final p = await serverProd(rid);
    expect(((p['lines'] as List).single as Map)['post_mortem_done'], 'yes');
  }, skip: skip);
}
