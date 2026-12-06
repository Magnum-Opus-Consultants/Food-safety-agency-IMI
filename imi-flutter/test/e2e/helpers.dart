// Helpers for the live end-to-end tests (test/e2e). Invented practice data on the test site only.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:imi_inspector/rules/morning_rules.dart' as rules;

/// A transport the tests can switch off (no signal) or make lose ONE server answer (the server got the call, the phone did not get
/// the answer), and that logs every /sync call (request messages and the server's results) for assertions.
class TestTransport extends http.BaseClient {
  final http.Client inner = http.Client();
  bool offline = false;
  bool dropNextSyncAnswer = false;
  final List<SyncCall> syncs = [];
  int refusedOffline = 0;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    if (offline) {
      refusedOffline++;
      throw const SocketException('e2e: no signal');
    }
    final isSync = request.url.path.endsWith('/api/v1/sync');
    String? reqBody;
    if (isSync && request is http.Request) reqBody = request.body;
    final res = await inner.send(request);
    if (!isSync) return res;
    final bytes = await res.stream.toBytes();
    dynamic body;
    try {
      body = jsonDecode(utf8.decode(bytes));
    } catch (_) {}
    final dropped = dropNextSyncAnswer;
    syncs.add(SyncCall(res.statusCode, reqBody == null ? null : jsonDecode(reqBody) as Map, body, dropped));
    if (dropped) {
      dropNextSyncAnswer = false;
      throw const SocketException('e2e: the answer was lost on the way back');
    }
    return http.StreamedResponse(Stream.value(bytes), res.statusCode, headers: res.headers, request: request, reasonPhrase: res.reasonPhrase);
  }

  /// Every per-message result the server returned (including answers the phone "lost").
  List<Map> get results => [
        for (final s in syncs)
          if (s.body is Map && (s.body as Map)['results'] is List) ...((s.body as Map)['results'] as List).whereType<Map>()
      ];

  List<Map> resultsFor(String messageId) => results.where((r) => r['message_id'] == messageId).toList();

  @override
  void close() => inner.close();
}

class SyncCall {
  final int status;
  final Map? request;
  final dynamic body;
  final bool dropped;
  SyncCall(this.status, this.request, this.body, this.dropped);
  List<Map> get messages => ((request?['messages'] as List?) ?? const []).whereType<Map>().toList();
}

// ---------------------------------------------------------------- valid Morning answers from the form JSON

List<Map> _items(Map form) => ((form['items'] as List?) ?? const []).whereType<Map>().toList();

String _okYesNo(Map item) {
  for (final a in const ['yes', 'no']) {
    if (a != item['fail_value'] && a != item['problem_value']) return a;
  }
  return 'yes';
}

/// A reading that passes its limit, checked with the rules' own parser (as the screens do before saving).
String _okReading(Object? direction, Object? limit) {
  final l = limit is num ? limit : num.parse(limit.toString());
  final v = direction == 'min' ? l + 3 : (direction == 'max' ? l - 3 : l);
  final text = v is int || v == v.roundToDouble() ? v.round().toString() : v.toStringAsFixed(1);
  final (canon, err) = rules.parseReading(text);
  if (err != null) throw StateError('reading $text: $err');
  return canon!;
}

/// Every Morning item answered validly: `item_key#slot` -> the answer object the screens pass to setAnswer.
Map<String, Map<String, dynamic>> validMorningAnswers(Map form, int chillers, Map? settings) {
  final out = <String, Map<String, dynamic>>{};
  for (final it in _items(form)) {
    final k = it['item_key'].toString();
    final kind = it['kind'];
    final perChiller = it['group_key'] == 'per_chiller';
    final slots = perChiller ? [for (var n = 1; n <= chillers; n++) n] : [1];
    if (kind == 'yes_no') {
      for (final s in slots) {
        out['$k#$s'] = {'answer': _okYesNo(it)};
      }
    } else if (kind == 'choice') {
      final opts = (it['options'] as List?) ?? const [];
      for (final s in slots) {
        out['$k#$s'] = {'answer': opts.contains('Fresh') ? 'Fresh' : opts.first.toString()};
      }
    } else if (kind == 'reading') {
      if (perChiller) {
        final lv = it['limit_variants'];
        for (final s in slots) {
          final lim = lv is Map ? (lv['limits'] as Map)['Fresh'] : it['limit_num'];
          out['$k#$s'] = {'value': _okReading(it['direction'], lim)};
        }
      } else {
        final need = (settings != null && settings[k] != null) ? (settings[k] as num).toInt() : ((it['repeat_min'] as num?)?.toInt() ?? 1);
        for (var s = 1; s <= need; s++) {
          final v = _okReading(it['direction'], it['limit_num']);
          out['$k#$s'] = it['number_required'] == true ? {'number': '$s', 'value': v} : {'value': v};
        }
      }
    } else if (kind == 'lot') {
      final fields = [for (final f in ((it['lot_fields'] as List?) ?? const [])) f.toString()];
      final lot = <String, dynamic>{'lot': 'E2E-1', 'insp': '10', 'doa': '0', 'dip': '0', 'em': '0', 'fit': '10'};
      const extra = {'species': 'Bovine', 'species_other': '', 'permits': 'yes', 'procedures': 'yes', 'lk': '0', 'defects': '', 'action': ''};
      for (final f in fields) {
        lot[f] = extra[f] ?? '';
      }
      out['$k#1'] = lot;
    } else if (kind == 'notifiable') {
      out['$k#1'] = {'status': 'none', 'disease': ''};
    }
  }
  return out;
}

// ---------------------------------------------------------------- a real PNG (the finger signature)

final List<int> _crcTable = List<int>.generate(256, (n) {
  var c = n;
  for (var k = 0; k < 8; k++) {
    c = (c & 1) != 0 ? 0xEDB88320 ^ (c >> 1) : c >> 1;
  }
  return c;
});

int _crc32(List<int> bytes) {
  var c = 0xFFFFFFFF;
  for (final b in bytes) {
    c = _crcTable[(c ^ b) & 0xFF] ^ (c >> 8);
  }
  return (c ^ 0xFFFFFFFF) & 0xFFFFFFFF;
}

List<int> _u32(int v) => [(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF];

List<int> _chunk(String type, List<int> data) {
  final td = [...ascii.encode(type), ...data];
  return [..._u32(data.length), ...td, ..._u32(_crc32(td))];
}

/// A 160x70 greyscale PNG with a scribble, as a data URL ('data:image/png;base64,...').
String signaturePngDataUrl() {
  const w = 160, h = 70;
  final raw = BytesBuilder();
  for (var y = 0; y < h; y++) {
    raw.addByte(0); // filter: none
    for (var x = 0; x < w; x++) {
      final onLine = (y - (h ~/ 2 + ((x % 40) - 20).abs() - 10)).abs() <= 1;
      raw.addByte(onLine ? 0 : 255);
    }
  }
  final ihdr = [..._u32(w), ..._u32(h), 8, 0, 0, 0, 0];
  final png = <int>[
    0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A,
    ..._chunk('IHDR', ihdr),
    ..._chunk('IDAT', ZLibEncoder().convert(raw.toBytes())),
    ..._chunk('IEND', const []),
  ];
  return 'data:image/png;base64,${base64.encode(png)}';
}

/// Waits (polling, max [timeout]) until [cond] holds.
Future<void> waitFor(FutureOr<bool> Function() cond, {Duration timeout = const Duration(seconds: 30), String? what}) async {
  final end = DateTime.now().add(timeout);
  while (!(await cond())) {
    if (DateTime.now().isAfter(end)) throw TimeoutException('waited too long for ${what ?? 'a condition'}');
    await Future<void>.delayed(const Duration(milliseconds: 200));
  }
}
