// Port of frontend/lib/phone/ids.mjs (and backend/ledger/ids.py): the day record's number is UUIDv5 of "abattoir|date|shift".
// Plus the times the phone writes: South African dates (Africa/Johannesburg is UTC+2 all year, no summer time: sync.py SA) and
// JavaScript-style ISO times (toISOString: milliseconds, Z), as the web phone sends them.
import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';

const String recordNamespace = '6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d';

List<int> _hexToBytes(String h) {
  final s = h.replaceAll('-', '');
  return [for (var i = 0; i < s.length; i += 2) int.parse(s.substring(i, i + 2), radix: 16)];
}

String _toHex(List<int> b) => b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();

String uuid5(String namespace, String name) {
  final h = sha1.convert([..._hexToBytes(namespace), ...utf8.encode(name)]).bytes.sublist(0, 16);
  h[6] = (h[6] & 0x0f) | 0x50;
  h[8] = (h[8] & 0x3f) | 0x80;
  final x = _toHex(h);
  return '${x.substring(0, 8)}-${x.substring(8, 12)}-${x.substring(12, 16)}-${x.substring(16, 20)}-${x.substring(20)}';
}

String recordId(String abattoirId, String date, String shift) => uuid5(recordNamespace, '$abattoirId|$date|$shift');

/// A random UUID v4 (crypto.randomUUID()).
String uuid4([Random? rng]) {
  final r = rng ?? Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final x = _toHex(b);
  return '${x.substring(0, 8)}-${x.substring(8, 12)}-${x.substring(12, 16)}-${x.substring(16, 20)}-${x.substring(20)}';
}

/// yyyy-mm-dd in South Africa (UTC+2, no summer time).
String saDate(DateTime t) {
  final s = t.toUtc().add(const Duration(hours: 2));
  return '${s.year.toString().padLeft(4, '0')}-${s.month.toString().padLeft(2, '0')}-${s.day.toString().padLeft(2, '0')}';
}

/// new Date().toISOString(): UTC, milliseconds, 'Z'.
String isoMs(DateTime t) {
  final u = t.toUtc();
  String p(int v, [int n = 2]) => v.toString().padLeft(n, '0');
  return '${p(u.year, 4)}-${p(u.month)}-${p(u.day)}T${p(u.hour)}:${p(u.minute)}:${p(u.second)}.${p(u.millisecond, 3)}Z';
}
