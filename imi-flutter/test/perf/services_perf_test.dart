// Performance probes of the real services (ImiServicesImpl) against a small local HTTP server: connections used, whether gzip is
// asked for, sign-in wall time with a slow server, how often the rules run per day read and per answer, and the store reads at init.
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart' show debugPrint;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/io_client.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/perf_counters.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/store.dart';

const abs = ['aaaaaaaa-0000-4000-8000-00000000000a', 'aaaaaaaa-0000-4000-8000-00000000000b', 'aaaaaaaa-0000-4000-8000-00000000000c'];

/// A local Django stand-in: every answer after [delay]; records the connections, the order of the calls and how many overlapped.
class LocalServer {
  late HttpServer server;
  final Duration delay;
  final Set<int> connections = {};
  final List<String> paths = [];
  final List<String?> acceptEncoding = [];
  int inFlight = 0, maxInFlight = 0;
  LocalServer(this.delay);

  String get base => 'http://127.0.0.1:${server.port}';

  Future<void> start() async {
    server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    server.listen(_handle);
  }

  Future<void> _handle(HttpRequest req) async {
    connections.add(req.connectionInfo!.remotePort);
    final path = req.uri.path.replaceFirst('/api/v1/', '');
    paths.add(path);
    acceptEncoding.add(req.headers.value('accept-encoding'));
    inFlight++;
    if (inFlight > maxInFlight) maxInFlight = inFlight;
    final body = await utf8.decodeStream(req);
    await Future<void>.delayed(delay);
    inFlight--;
    Object out;
    switch (path) {
      case 'auth/login':
        out = {'token': 'tok', 'device_id': '11111111-2222-4333-8444-555555555555', 'person_id': 'p-ann', 'login_hint': 'ann',
            'display_name': 'ANN', 'roles': ['inspector'], 'assignments': []};
      case 'auth/me':
        out = {'person_id': 'p-ann', 'display_name': 'ANN', 'roles': ['inspector'], 'assignments': []};
      case 'setup':
        out = {
          'abattoirs': [
            for (final a in abs) {'abattoir_id': a, 'code': 'PR-${a.substring(a.length - 1)}', 'name': 'X', 'species_group': 'red_meat', 'chiller_count': 2}
          ],
          'site_settings': {for (final a in abs) a: {'pre.ster': 5, 'pre.hw': 5}},
        };
      case 'forms/RM-MORNING/current':
        out = FakeServices.form();
      case 'phone/fsa-people':
        out = {'person_id': 'p-ann', 'abattoirs': {abs[0]: [{'person_id': 'p-sam', 'display_name': 'Sam', 'role': 'veterinarian'}]}};
      case 'sync':
        final b = jsonDecode(body) as Map;
        out = {
          'results': [
            for (final m in (b['messages'] as List).cast<Map>())
              {'message_id': m['message_id'], 'outcome': 'accepted', 'received_at': '2026-11-26T07:00:00+02:00', 'warnings': [],
                if (m['type'] == 'entry.set') 'chain_seq': 11}
          ]
        };
      case 'me/notifications':
        out = {'notifications': []};
      default:
        out = path.endsWith('/state') ? {'values': {}, 'last_chain_seq': 10, 'value_seqs': {}, 'held_count': 0} : {'detail': 'x'};
    }
    req.response.headers.contentType = ContentType.json;
    req.response.write(jsonEncode(out));
    await req.response.close();
  }
}

/// A store that counts reads (as the encrypted store would do them: one query each).
class CountingStore extends MemoryKvStore {
  int gets = 0;
  @override
  Future<dynamic> get(String key) {
    gets++;
    return super.get(key);
  }
}

void main() {
  test('PERF services: connections, gzip, sign-in time with a slow server, rules runs per read and per answer', () async {
    final srv = LocalServer(const Duration(milliseconds: 60));
    await srv.start();
    addTearDown(() => srv.server.close(force: true));
    final store = CountingStore();
    final imi = ImiServicesImpl(
        api: ApiClient(client: IOClient(HttpClient()), baseUrl: srv.base), store: store, autoSync: false,
        now: () => DateTime.utc(2026, 11, 26, 5, 0, 0));
    await imi.init();
    final initGets = store.gets;

    await imi.api.call('warm-up'); // the first socket on a test machine can take seconds to open: not what is measured
    srv.paths.clear();
    final sw = Stopwatch()..start();
    await imi.signIn('ann', 'pw');
    final signInMs = sw.elapsedMilliseconds;
    final signInPaths = [...srv.paths];
    final signInOverlap = srv.maxInFlight;
    await imi.syncNow();

    // 7 days on the device, 20 answers each.
    final rids = <String>[];
    for (var d = 0; d < 7; d++) {
      final rec = await imi.openShift(abs[d % 3], '2026-11-${(20 + d).toString().padLeft(2, '0')}', 'Shift 1');
      rids.add(rec.recordId);
      for (var i = 0; i < 10; i++) {
        await imi.setAnswer(rec.recordId, ['pre.facility', 'pre.water_supply', 'pre.drains', 'pre.floor', 'pre.soap'][i % 5], i.isEven ? 'yes' : 'no');
      }
    }
    await imi.syncNow();
    await Future<void>.delayed(const Duration(milliseconds: 300));

    PerfCounters.reset();
    await imi.days();
    final firstDays = PerfCounters.snapshot();
    PerfCounters.reset();
    await imi.days();
    await imi.days();
    final twoMoreDays = PerfCounters.snapshot();
    PerfCounters.reset();
    await imi.setAnswer(rids.last, 'pre.stun_eq', 'yes');
    await imi.day(rids.last);
    await imi.days();
    final perAnswer = PerfCounters.snapshot();
    await imi.syncNow();
    await Future<void>.delayed(const Duration(milliseconds: 300));

    debugPrint('PERF init store reads: $initGets');
    debugPrint('PERF sign-in: ${signInMs}ms (server answers each call after 60 ms), calls $signInPaths, max overlapping $signInOverlap');
    debugPrint('PERF HTTP: ${srv.paths.length} calls over ${srv.connections.length} connection(s); Accept-Encoding ${srv.acceptEncoding.toSet()}');
    debugPrint('PERF days() first: $firstDays | days() twice more: $twoMoreDays | setAnswer + day() + days(): $perAnswer');

    // Every call asks for gzip (Dart's HttpClient adds it and unpacks the answer).
    expect(srv.acceptEncoding.every((e) => e != null && e.contains('gzip')), isTrue);
    // One client for everything: connections are kept alive and reused.
    expect(srv.connections.length, lessThanOrEqualTo(4));
    PerfBudget.check(initGets: initGets, signInOverlap: signInOverlap, twoMoreDays: twoMoreDays, perAnswer: perAnswer);
    await imi.dispose();
  });
}

/// Budgets filled in from the measured numbers after the optimisation (see the report). Empty before.
class PerfBudget {
  static void check({required int initGets, required int signInOverlap, required Map<String, int> twoMoreDays, required Map<String, int> perAnswer}) {
    expect(signInOverlap, greaterThanOrEqualTo(3)); // before: 1 (setup, form, staff one after the other)
    expect(twoMoreDays['rules.evaluate'] ?? 0, 0); // before: 14 (7 per days() call)
    expect(perAnswer['rules.evaluate'] ?? 0, lessThanOrEqualTo(1)); // before: 9
  }
}
