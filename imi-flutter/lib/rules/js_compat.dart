// Small helpers that reproduce the JavaScript semantics morning.mjs relies on (String(x), x.trim(), Number(x), truthiness,
// JSON.stringify of a string, and how JavaScript prints a number), so the Dart port gives byte-for-byte the same texts and
// fingerprints as the web phone and the server. Pure: no storage, no network, no clock.

/// JavaScript truthiness: null, false, 0, NaN and '' are false; everything else (including empty lists and maps) is true.
bool jsTruthy(Object? v) {
  if (v == null) return false;
  if (v is bool) return v;
  if (v is num) return v != 0 && !v.isNaN;
  if (v is String) return v.isNotEmpty;
  return true;
}

/// `obj.name` in JavaScript: the value when [obj] is a map, else null (undefined).
Object? jsProp(Object? obj, String name) => obj is Map ? obj[name] : null;

/// The whitespace JavaScript's String.prototype.trim removes (WhiteSpace and LineTerminator of ECMA-262).
bool _jsSpace(int c) =>
    c == 0x09 || c == 0x0A || c == 0x0B || c == 0x0C || c == 0x0D || c == 0x20 || c == 0xA0 || c == 0x1680 ||
    (c >= 0x2000 && c <= 0x200A) || c == 0x2028 || c == 0x2029 || c == 0x202F || c == 0x205F || c == 0x3000 || c == 0xFEFF;

/// JavaScript's `s.trim()` (Dart's trim also removes U+0085, JavaScript does not).
String jsTrim(String s) {
  var a = 0, b = s.length;
  while (a < b && _jsSpace(s.codeUnitAt(a))) {
    a++;
  }
  while (b > a && _jsSpace(s.codeUnitAt(b - 1))) {
    b--;
  }
  return s.substring(a, b);
}

/// JavaScript's `String(v)`. A Dart null stands for JavaScript's undefined (a missing property), so it gives 'undefined'.
String jsString(Object? v) {
  if (v == null) return 'undefined';
  if (v is String) return v;
  if (v is bool) return v ? 'true' : 'false';
  if (v is num) return jsNumStr(v);
  if (v is List) return v.map((e) => e == null ? '' : jsString(e)).join(',');
  if (v is Map) return '[object Object]';
  return v.toString();
}

/// How JavaScript prints a number (Number.prototype.toString(), radix 10).
String jsNumStr(num n) {
  if (n is int) return n.toString();
  final d = n.toDouble();
  if (d.isNaN) return 'NaN';
  if (d.isInfinite) return d > 0 ? 'Infinity' : '-Infinity';
  if (d == 0) return '0';
  final neg = d < 0;
  // Dart prints the shortest round-trip digits, as JavaScript does; only the layout differs.
  final s = d.abs().toString();
  var mant = s;
  var exp = 0;
  final ei = s.indexOf('e');
  if (ei >= 0) {
    mant = s.substring(0, ei);
    exp = int.parse(s.substring(ei + 1));
  }
  final dot = mant.indexOf('.');
  final intPart = dot >= 0 ? mant.substring(0, dot) : mant;
  final frac = dot >= 0 ? mant.substring(dot + 1) : '';
  var digits = intPart + frac;
  var point = intPart.length + exp;
  var lead = 0;
  while (lead < digits.length - 1 && digits[lead] == '0') {
    lead++;
  }
  digits = digits.substring(lead);
  point -= lead;
  var end = digits.length;
  while (end > 1 && digits[end - 1] == '0') {
    end--;
  }
  digits = digits.substring(0, end);
  final k = digits.length;
  String out;
  if (k <= point && point <= 21) {
    out = digits + '0' * (point - k);
  } else if (0 < point && point <= 21) {
    out = '${digits.substring(0, point)}.${digits.substring(point)}';
  } else if (-6 < point && point <= 0) {
    out = '0.${'0' * -point}$digits';
  } else {
    final e = point - 1;
    final es = e < 0 ? '-${-e}' : '+$e';
    out = k == 1 ? '${digits}e$es' : '${digits[0]}.${digits.substring(1)}e$es';
  }
  return neg ? '-$out' : out;
}

final RegExp _decLit = RegExp(r'^[+-]?(\d+\.?\d*([eE][+-]?\d+)?|\.\d+([eE][+-]?\d+)?)$');
final RegExp _hexLit = RegExp(r'^0[xX][0-9a-fA-F]+$');
final RegExp _octLit = RegExp(r'^0[oO][0-7]+$');
final RegExp _binLit = RegExp(r'^0[bB][01]+$');
const double _maxSafe = 9007199254740991;

num _tidy(double d) => (d.isFinite && d == d.truncateToDouble() && d.abs() <= _maxSafe) ? d.toInt() : d;

BigInt _bigOf(String digits, int radix) => BigInt.parse(digits, radix: radix);

/// JavaScript's `Number(v)`. A Dart null gives 0 (as JavaScript's null); whole results within the safe range come back as int.
num jsNumber(Object? v) {
  if (v == null) return 0;
  if (v is bool) return v ? 1 : 0;
  if (v is int) return v;
  if (v is double) return _tidy(v);
  if (v is List) {
    if (v.isEmpty) return 0;
    if (v.length == 1) return jsNumber(v[0] == null ? '' : jsString(v[0]));
    return double.nan;
  }
  if (v is! String) return double.nan;
  final s = jsTrim(v);
  if (s.isEmpty) return 0;
  if (s == 'Infinity' || s == '+Infinity') return double.infinity;
  if (s == '-Infinity') return double.negativeInfinity;
  if (_decLit.hasMatch(s)) return _tidy(double.parse(s));
  if (_hexLit.hasMatch(s)) return _tidy(_bigOf(s.substring(2), 16).toDouble());
  if (_octLit.hasMatch(s)) return _tidy(_bigOf(s.substring(2), 8).toDouble());
  if (_binLit.hasMatch(s)) return _tidy(_bigOf(s.substring(2), 2).toDouble());
  return double.nan;
}

String _hex4(int c) => c.toRadixString(16).padLeft(4, '0');

/// JavaScript's `JSON.stringify(s)` for a string (well-formed: lone surrogates escaped as \udxxx; other text kept raw).
String jsJsonString(String s) {
  final b = StringBuffer('"');
  final n = s.length;
  for (var i = 0; i < n; i++) {
    final c = s.codeUnitAt(i);
    switch (c) {
      case 0x22:
        b.write(r'\"');
      case 0x5C:
        b.write(r'\\');
      case 0x08:
        b.write(r'\b');
      case 0x0C:
        b.write(r'\f');
      case 0x0A:
        b.write(r'\n');
      case 0x0D:
        b.write(r'\r');
      case 0x09:
        b.write(r'\t');
      default:
        if (c < 0x20) {
          b.write('\\u${_hex4(c)}');
        } else if (c >= 0xD800 && c <= 0xDBFF) {
          if (i + 1 < n) {
            final d = s.codeUnitAt(i + 1);
            if (d >= 0xDC00 && d <= 0xDFFF) {
              b.writeCharCode(c);
              b.writeCharCode(d);
              i++;
              continue;
            }
          }
          b.write('\\u${_hex4(c)}');
        } else if (c >= 0xDC00 && c <= 0xDFFF) {
          b.write('\\u${_hex4(c)}');
        } else {
          b.writeCharCode(c);
        }
    }
  }
  b.write('"');
  return b.toString();
}
