// The Morning rules for the PHONE, in Dart: a line-by-line port of frontend/lib/rules/morning.mjs (itself a port of the server's
// backend/rules/morning.py, R1 to R8, R12, R14). It passes the same shared vectors (shared/rules-vectors.json), including the server's
// fingerprints byte for byte (test/rules/morning_rules_test.dart).
// Numbers are handled as TEXT (never floats), so 7.00004 is never rounded to 7. No storage, no network, no clock.
//
// Function-level API (same names as the web, Dart style): parseReading, judge, lotEval, lotProblem, evaluate, decideCheck,
// canonicalJson, canonicalFacts, morningFingerprint, productionProbe, readingText.
// Interface adapter for the UI: MorningRulesImpl (implements MorningRules from lib/core/services.dart).

import 'dart:convert' show utf8;

import 'package:crypto/crypto.dart' show sha256;

import '../core/services.dart';
import 'day_form.dart';
import 'js_compat.dart';
import '../core/perf_counters.dart';

export 'day_form.dart';
export 'js_compat.dart' show jsNumStr, jsString, jsTrim;

// D7 (Louis, 13 Nov 2026): a reading is a whole number or has at most 2 decimals, judged on the digits exactly as typed (7.000 is three
// decimals). The form's own limits keep their 4 stored decimals (see _limText).
const int maxDecimals = 2;
// Codex round 2, finding E: the cap above is for a NEW reading where it is typed. A reading already saved is read with the cap of
// before D7 (4 decimals) in the evaluation and the fingerprint, exactly as the server does (STORED_MAX_DECIMALS).
const int storedMaxDecimals = 4;
const int _maxIntDigits = 15;
final RegExp _num = RegExp(r'^-?\d+(\.\d+)?$');
final RegExp _whole = RegExp(r'^\d+$');

// ---------- R1 ----------

/// R1: parse a typed reading. Returns (canonical text, null) or (null, 'empty' | 'not_a_number' | 'too_many_decimals').
/// Pass `null` as [maxDecimals] for no cap; pass [storedMaxDecimals] for a reading already saved.
(String?, String?) parseReading(Object? text, [int? maxDecimals = maxDecimals]) {
  if (text == null) return (null, 'empty');
  var c = jsTrim(jsString(text));
  if (c == '') return (null, 'empty');
  c = c.replaceAll('−', '-').replaceAll('–', '-');
  if (','.allMatches(c).length == 1 && !c.contains('.')) c = c.replaceFirst(',', '.');
  if (!_num.hasMatch(c)) return (null, 'not_a_number');
  final neg = c.startsWith('-');
  final body = neg ? c.substring(1) : c;
  final parts = body.split('.');
  var whole = parts[0];
  var frac = parts.length > 1 ? parts[1] : '';
  if (maxDecimals != null && frac.length > maxDecimals) return (null, 'too_many_decimals');
  whole = whole.replaceFirst(RegExp(r'^0+'), '');
  if (whole.isEmpty) whole = '0';
  if (whole.length > _maxIntDigits) return (null, 'not_a_number');
  frac = frac.replaceFirst(RegExp(r'0+$'), '');
  var out = whole + (frac.isNotEmpty ? '.$frac' : '');
  if (neg && out != '0') out = '-$out';
  return (out, null);
}

class _Dec {
  final bool neg;
  final String w, f;
  _Dec(this.neg, this.w, this.f);
}

// Exact comparison of two decimal texts (no floats, no decimal cap, like Python's Decimal).
_Dec _normDec(Object? x) {
  final c = jsTrim(jsString(x)).replaceAll('−', '-');
  if (!_num.hasMatch(c)) throw FormatException('not a decimal: ${jsString(x)}');
  final neg = c.startsWith('-');
  final parts = (neg ? c.substring(1) : c).split('.');
  var w = parts[0].replaceFirst(RegExp(r'^0+'), '');
  if (w.isEmpty) w = '0';
  final f = (parts.length > 1 ? parts[1] : '').replaceFirst(RegExp(r'0+$'), '');
  return _Dec(neg && !(w == '0' && f == ''), w, f);
}

int _cmpDec(Object? a, Object? b) {
  final x = _normDec(a), y = _normDec(b);
  if (x.neg != y.neg) return x.neg ? -1 : 1;
  final len = x.f.length > y.f.length ? x.f.length : y.f.length;
  final fa = x.f.padRight(len, '0'), fb = y.f.padRight(len, '0');
  int mag;
  if (x.w.length != y.w.length) {
    mag = x.w.length < y.w.length ? -1 : 1;
  } else if (x.w != y.w) {
    mag = x.w.compareTo(y.w) < 0 ? -1 : 1;
  } else if (fa != fb) {
    mag = fa.compareTo(fb) < 0 ? -1 : 1;
  } else {
    mag = 0;
  }
  return x.neg ? -mag : mag;
}

/// R1: 'ok' or 'out'. Exactly on the limit is OK. [direction] is 'max' or 'min'. Values and limits may be text or numbers.
String judge(Object? value, Object? direction, Object? limit) {
  final c = _cmpDec(value, limit);
  if (direction == 'max') return c <= 0 ? 'ok' : 'out';
  if (direction == 'min') return c >= 0 ? 'ok' : 'out';
  throw ArgumentError('direction must be max or min');
}

String? _limText(Object? d) => parseReading(jsString(d), null).$1;

// ---------- R6 ----------

class LotResult {
  final bool ok;
  final String msg;
  const LotResult(this.ok, this.msg);
  @override
  String toString() => 'LotResult($ok, $msg)';
}

const List<String> _lotBase = ['lot', 'insp', 'doa', 'dip', 'em', 'fit'];

List<dynamic> _lotFields(Object? item) {
  final f = jsTruthy(item) ? jsProp(item, 'lot_fields') : null;
  return jsTruthy(f) && f is List ? f : const [];
}

double _n(String s) => s != '' ? jsNumber(s).toDouble() : 0;
String _ns(double d) => jsNumStr(d);

/// R6: judge one ante-mortem lot. [item] is the form's lot item; a v1 lot item (no lot_fields) is judged exactly as before.
LotResult lotEval(Object? lot, [Object? item]) {
  final fields = _lotFields(item);
  if (fields.isNotEmpty) return _lotEvalV2(lot, item, fields);
  const ks = ['insp', 'doa', 'dip', 'em', 'fit'];
  final g = <String, String>{};
  for (final k in [...ks, 'lot']) {
    g[k] = jsTrim(jsString(jsProp(lot, k) ?? ''));
  }
  if (ks.any((k) => g[k] != '' && !_whole.hasMatch(g[k]!))) return const LotResult(false, 'Whole numbers only (0 or more).');
  if (g['lot'] == '' || g['insp'] == '' || g['fit'] == '') {
    return const LotResult(false, 'The lot, the number inspected and the number fit for slaughter are needed.');
  }
  final n = {for (final k in ks) k: _n(g[k]!)};
  if (n['fit']! > n['insp']!) return const LotResult(false, 'The number fit is more than the number inspected.');
  final s = n['fit']! + n['doa']! + n['dip']!;
  if (s != n['insp']) {
    return LotResult(true,
        'Check: fit ${_ns(n['fit']!)} + dead on arrival ${_ns(n['doa']!)} + dead in pen ${_ns(n['dip']!)} = ${_ns(s)}, inspected ${_ns(n['insp']!)}.');
  }
  return const LotResult(true, '');
}

LotResult _lotEvalV2(Object? lot, Object? item, List<dynamic> fields) {
  final ks = ['insp', 'doa', 'dip', 'em', 'fit', if (fields.contains('lk')) 'lk'];
  final g = <String, String>{};
  for (final k in [...ks, 'lot']) {
    g[k] = jsTrim(jsString(jsProp(lot, k) ?? ''));
  }
  if (ks.any((k) => g[k] != '' && !_whole.hasMatch(g[k]!))) return const LotResult(false, 'Whole numbers only (0 or more).');
  if (g['lot'] == '' || g['insp'] == '' || g['fit'] == '') {
    return const LotResult(false, 'The lot / range number, the number inspected and the number fit for slaughter are needed.');
  }
  final n = <String, double>{'lk': 0};
  for (final k in ks) {
    n[k] = _n(g[k]!);
  }
  if (n['fit']! > n['insp']!) return const LotResult(false, 'The number fit is more than the number inspected.');
  if (n['lk']! > n['insp']!) return const LotResult(false, 'The last kill is more than the number inspected.');
  if (fields.contains('species')) {
    final sp = jsTrim(jsString(jsProp(lot, 'species') ?? ''));
    final o = jsProp(item, 'species_options');
    final opts = jsTruthy(o) && o is List ? o : const [];
    if (sp == '' || (opts.isNotEmpty && !opts.contains(sp))) return const LotResult(false, 'Choose the species.');
    if (sp == 'Other' && fields.contains('species_other') && _blank(jsProp(lot, 'species_other'))) {
      return const LotResult(false, 'Type the species.');
    }
  }
  for (final fq in const [
    ['permits', 'Permits / removal certificates present?'],
    ['procedures', 'Ante-mortem procedures followed correctly?'],
  ]) {
    final a = jsString(jsProp(lot, fq[0]) ?? '');
    if (fields.contains(fq[0]) && a != 'yes' && a != 'no') return LotResult(false, 'Answer: ${fq[1]}');
  }
  final s = n['fit']! + n['doa']! + n['dip']! + n['em']! + n['lk']!;
  if (s != n['insp']) {
    return LotResult(true,
        'Check: fit ${_ns(n['fit']!)} + dead on arrival ${_ns(n['doa']!)} + dead in pen ${_ns(n['dip']!)} + emergency ${_ns(n['em']!)} + last kill ${_ns(n['lk']!)} = ${_ns(s)}, inspected ${_ns(n['insp']!)}.');
  }
  return const LotResult(true, '');
}

/// Form v2 (addendum 08 3.4): a lot with a problem needs "action taken" before MAY (the server's lot_problem).
bool lotProblem(Object? lot) {
  if (jsString(jsProp(lot, 'procedures') ?? '') == 'no') return true;
  for (final k in const ['doa', 'dip', 'em', 'lk']) {
    final v = jsTrim(jsString(jsProp(lot, k) ?? ''));
    if (_whole.hasMatch(v) && jsNumber(v) > 0) return true;
  }
  return !_blank(jsProp(lot, 'defects'));
}

// ---------- helpers ----------

String _slotText(Object? slot) => slot is num ? jsNumStr(slot) : jsString(slot);

/// The answer key of an item slot, as the web and the server spell it: `item_key#slot`.
String slotKey(Object? itemKey, Object? slot) => '${jsString(itemKey)}#${_slotText(slot)}';

/// The slots present for an item (numbers after `item_key#`), sorted.
List<num> slotsOf(Map values, String itemKey) {
  final out = <num>[];
  for (final k0 in values.keys) {
    final k = jsString(k0);
    final i = k.lastIndexOf('#');
    if (i > 0 && k.substring(0, i) == itemKey && _whole.hasMatch(k.substring(i + 1))) out.add(jsNumber(k.substring(i + 1)));
  }
  out.sort((a, b) => a.compareTo(b));
  return out;
}

bool _blank(Object? v) => v == null || jsTrim(jsString(v)) == '';
String _short(String l) => l.endsWith('?') ? l.substring(0, l.length - 1) : l;
String _chillerLabel(String l, int n) => l.replaceFirst('Chiller:', 'Chiller $n:');
String _readingName(String l) => l.endsWith(' reading') ? l.substring(0, l.length - ' reading'.length) : l;
String _label(Object? item) => jsString(jsProp(item, 'label'));
String _key(Object? item) => jsString(jsProp(item, 'item_key'));

List<dynamic> _items(Map form) {
  final i = form['items'];
  if (i is List) return i;
  throw ArgumentError('form has no items');
}

// ---------- results ----------

class LotFinding {
  final String key;
  final String text;
  const LotFinding(this.key, this.text);
  Map<String, dynamic> toJson() => {'key': key, 'text': text};
}

class ShortReading {
  final String itemKey;
  final num required;
  final int complete;
  const ShortReading(this.itemKey, this.required, this.complete);
  Map<String, dynamic> toJson() => {'item_key': itemKey, 'required': required, 'complete': complete};
}

/// The result of [evaluate] (the web's `ev`). [toJson] gives the web's object with the same snake_case keys.
class MorningEvaluation {
  final List<String> fails;
  final List<String> missing;
  final List<String> amMissing;
  final List<String> photoWanted; // item_key#slot of failed items that want a photo
  final List<String> amProblems; // item_key#slot of ante-mortem problem answers (findings, not failed items)
  final List<String> hints; // R23 "McAuley's list" hints: never refuse anything
  final List<LotFinding> lotFindings;
  final List<ShortReading> shortReadings; // fewer complete readings than the site's pinned number (a deviation)
  final bool complete;
  const MorningEvaluation({
    required this.fails,
    required this.missing,
    required this.amMissing,
    required this.photoWanted,
    required this.amProblems,
    required this.hints,
    required this.lotFindings,
    required this.shortReadings,
    required this.complete,
  });

  Map<String, dynamic> toJson() => {
        'fails': fails,
        'missing': missing,
        'am_missing': amMissing,
        'photo_wanted': photoWanted,
        'am_problems': amProblems,
        'hints': hints,
        'lot_findings': [for (final f in lotFindings) f.toJson()],
        'short_readings': [for (final s in shortReadings) s.toJson()],
        'complete': complete,
      };
}

/// Called for every judgement [evaluate] makes, so the adapter can colour items without re-deriving the rules.
/// [slot] is the full `item_key#slot` key, or null for an item-level judgement. [level] is 'ok' | 'warn' | 'fail' | 'missing'.
typedef RuleSink = void Function(String itemKey, String? slot, String level, String message);

// ---------- R2 to R5 ----------

/// R2 to R5: evaluate the Morning. [form] is the form definition (with the day's `settings` for v2), [chillers] the abattoir's
/// number of chillers, [values] the day's answers keyed `item_key#slot`.
MorningEvaluation evaluate(Map form, Object? chillers, Map values) => evaluateWithSink(form, chillers, values, null);

/// [evaluate] with a [RuleSink] that receives every judgement (same result).
MorningEvaluation evaluateWithSink(Map form, Object? chillers, Map values, RuleSink? sink) {
  assert(PerfCounters.bump('rules.evaluate'));
  void note(String k, String? slot, String level, String msg) {
    if (sink != null) sink(k, slot, level, msg);
  }

  final items = _items(form);
  final fails = <String>[], missing = <String>[], amMissing = <String>[], photo = <String>[], problems = <String>[];
  final hints = <String>[];
  final lotFindings = <LotFinding>[];
  final shortReadings = <ShortReading>[];
  final sRaw = form['settings'];
  final Map settings = jsTruthy(sRaw) && sRaw is Map ? sRaw : const {};
  void hint(Object? item) {
    final h = jsProp(item, 'commence_hint');
    if (jsTruthy(h)) {
      final hs = jsString(h);
      if (!hints.contains(hs)) hints.add(hs);
    }
  }

  var groupDone = false;
  void fail(String label, Object? item, Object? slot) {
    fails.add(label);
    final sk = slotKey(_key(item), slot);
    if (jsTruthy(jsProp(item, 'photo_if_no'))) photo.add(sk);
    note(_key(item), sk, 'fail', label);
  }

  bool req(Object? item) => jsProp(item, 'required') != false;
  void miss(String k, String? slot, String m) {
    missing.add(m);
    note(k, slot, 'missing', m);
  }

  void chillerItem(Object? item, int n) {
    final ik = _key(item);
    final sk = slotKey(ik, n);
    final v = values[sk];
    final kind = jsProp(item, 'kind');
    if (kind == 'yes_no') {
      if (!jsTruthy(v) || _blank(jsProp(v, 'answer'))) {
        if (req(item)) miss(ik, sk, _chillerLabel(_label(item), n));
      } else if (jsProp(v, 'answer') == jsProp(item, 'fail_value')) {
        final fl = jsProp(item, 'fail_label');
        fail(jsTruthy(fl) ? 'Chiller $n ${jsString(fl)}' : '${_short(_chillerLabel(_label(item), n))}: No', item, n);
      } else {
        note(ik, sk, 'ok', '');
      }
    } else if (kind == 'reading') {
      if (!jsTruthy(v) || _blank(jsProp(v, 'value'))) {
        if (req(item)) miss(ik, sk, _chillerLabel(_label(item), n));
        return;
      }
      final (rv, err) = parseReading(jsProp(v, 'value'), storedMaxDecimals);
      if (err != null) {
        miss(ik, sk, 'Chiller $n: reading is not a number');
        return;
      }
      Object? lim;
      final lv = jsProp(item, 'limit_variants');
      if (jsTruthy(lv)) {
        final pick = values[slotKey(jsProp(lv, 'by_item'), n)];
        final limits = jsProp(lv, 'limits');
        final ans = jsProp(pick, 'answer');
        if (!jsTruthy(pick) || _blank(ans) || !(limits is Map && limits.containsKey(jsString(ans)))) {
          miss(ik, sk, 'Chiller $n: Fresh or Frozen?');
          return;
        }
        lim = limits[jsString(ans)];
      } else {
        lim = jsProp(item, 'limit_num');
      }
      final dir = jsProp(item, 'direction');
      if (judge(rv, dir, lim) == 'out') {
        final word = dir == 'max' ? 'over the limit' : 'under the limit';
        final tail = dir == 'max' ? 'or below' : 'or more';
        final u = jsTruthy(jsProp(item, 'unit')) ? jsString(jsProp(item, 'unit')) : '';
        fail('Chiller $n: product at $rv $u is $word (${_limText(lim)} $u $tail)', item, n);
      } else {
        note(ik, sk, 'ok', '');
      }
    } else if (kind == 'choice') {
      if ((!jsTruthy(v) || _blank(jsProp(v, 'answer'))) && req(item)) {
        miss(ik, sk, _chillerLabel(_label(item), n));
      } else {
        note(ik, sk, 'ok', '');
      }
    }
  }

  for (final item in items) {
    final k = _key(item);
    if (jsProp(item, 'group_key') == 'per_chiller') {
      if (groupDone) continue;
      groupDone = true;
      final group = items.where((i) => jsProp(i, 'group_key') == 'per_chiller').toList();
      final nc = jsNumber(chillers);
      for (var n = 1; n <= nc; n++) {
        for (final gi in group) {
          chillerItem(gi, n);
        }
      }
      continue;
    }
    if (k.startsWith('am.')) continue;
    final kind = jsProp(item, 'kind');
    if (kind == 'yes_no') {
      final sk = slotKey(k, 1);
      final v = values[sk];
      if (!jsTruthy(v) || _blank(jsProp(v, 'answer'))) {
        if (req(item)) miss(k, sk, _label(item));
      } else if (jsProp(v, 'answer') == jsProp(item, 'fail_value')) {
        fail('${_short(_label(item))}: No', item, 1);
        hint(item);
      } else {
        note(k, sk, 'ok', '');
      }
    } else if (kind == 'choice') {
      final sk = slotKey(k, 1);
      final v = values[sk];
      if ((!jsTruthy(v) || _blank(jsProp(v, 'answer'))) && req(item)) {
        miss(k, sk, _label(item));
      } else {
        note(k, sk, 'ok', '');
      }
    } else if (kind == 'reading') {
      final name = _readingName(_label(item));
      final numberRequired = jsTruthy(jsProp(item, 'number_required'));
      final dir = jsProp(item, 'direction');
      var done = 0, outs = 0;
      for (final s in slotsOf(values, k)) {
        final sk = slotKey(k, s);
        final v = values[sk];
        if (!jsTruthy(v)) continue;
        final hasNo = !_blank(jsProp(v, 'number')), hasT = !_blank(jsProp(v, 'value'));
        if (numberRequired) {
          if (!hasNo && !hasT) continue;
          if (!hasNo || !hasT) {
            miss(k, sk, '$name reading incomplete');
            continue;
          }
        } else if (!hasT) {
          continue;
        }
        final (rv, err) = parseReading(jsProp(v, 'value'), storedMaxDecimals);
        if (err != null) {
          miss(k, sk, '$name reading incomplete');
          continue;
        }
        done++;
        if (judge(rv, dir, jsProp(item, 'limit_num')) == 'out') {
          outs++;
          final who = numberRequired ? '$name ${jsTrim(jsString(jsProp(v, 'number')))}' : name;
          final rel = dir == 'min' ? 'below' : 'above';
          final u = jsTruthy(jsProp(item, 'unit')) ? jsString(jsProp(item, 'unit')) : '';
          fail('$who: $rv $u is $rel ${_limText(jsProp(item, 'limit_num'))} $u', item, s);
        } else {
          note(k, sk, 'ok', '');
        }
      }
      if (jsProp(item, 'commence_hint_when') == 'all_out' && done > 0 && outs == done) hint(item);
      final num need = req(item) ? jsNumber(settings.containsKey(k) ? settings[k] : (jsProp(item, 'repeat_min') ?? 1)) : 0;
      if (settings.containsKey(k) && done < need) {
        shortReadings.add(ShortReading(k, need, done)); // only against the SITE's number
        note(k, null, 'warn', '$done complete readings, the abattoir\'s number is ${jsNumStr(need)}');
      }
      if (done < need) miss(k, null, need > 1 ? '$name: at least ${jsNumStr(need)} readings ($done so far)' : _label(item));
    }
  }

  final am = items.where((i) => _key(i).startsWith('am.')).toList();
  final yn = am.where((i) => jsProp(i, 'kind') == 'yes_no').toList();
  bool unanswered(Object? i) {
    final v = values[slotKey(_key(i), 1)];
    return !jsTruthy(v) || _blank(jsProp(v, 'answer'));
  }

  if (yn.any(unanswered)) {
    final m = 'answer the ${yn.length} questions';
    amMissing.add(m);
    for (final i in yn.where(unanswered)) {
      note(_key(i), slotKey(_key(i), 1), 'missing', m);
    }
  }
  for (final i in yn) {
    final sk = slotKey(_key(i), 1);
    final v = values[sk];
    final pv = jsProp(i, 'problem_value'), fv = jsProp(i, 'fail_value');
    final ans = jsProp(v, 'answer');
    if (jsTruthy(v) && jsTruthy(pv) && ans == pv) {
      problems.add(sk);
      final lab = _label(i).replaceFirst(' (Yes = problem)', '');
      note(_key(i), sk, 'warn', '${_short(lab)}: ${pv == 'yes' ? 'Yes' : 'No'}');
    }
    if (jsTruthy(v) && jsTruthy(fv) && ans == fv) {
      final a = jsString(ans);
      fail('Ante-mortem: ${_short(_label(i))}: ${a.isEmpty ? '' : a[0].toUpperCase()}${a.length > 1 ? a.substring(1) : ''}', i, 1);
    } else if (!unanswered(i)) {
      note(_key(i), sk, 'ok', '');
    }
  }
  for (final li in am.where((i) => jsProp(i, 'kind') == 'lot')) {
    final lk = _key(li);
    final liveS = [
      for (final s in slotsOf(values, lk))
        if (!jsTruthy(jsProp(values[slotKey(lk, s)], 'removed'))) (s, values[slotKey(lk, s)])
    ];
    final minLots = jsNumber(jsProp(li, 'repeat_min') ?? 1);
    final results = [for (final (_, x) in liveS) lotEval(x, li)];
    if (liveS.length < minLots || !results.every((r) => r.ok)) {
      const m = 'complete the lot details';
      amMissing.add(m);
      note(lk, null, 'missing', m);
    }
    for (var j = 0; j < liveS.length; j++) {
      final sk = slotKey(lk, liveS[j].$1);
      final r = results[j];
      note(lk, sk, r.ok ? (r.msg.isEmpty ? 'ok' : 'warn') : 'missing', r.msg);
    }
    final fields = _lotFields(li);
    for (final (s, x) in fields.isNotEmpty ? liveS : const <(num, Object?)>[]) {
      final sk = slotKey(lk, s);
      final t = jsTrim(jsString(jsProp(x, 'lot') ?? ''));
      final name = t.isNotEmpty ? t : '#${jsNumStr(s)}';
      if (fields.contains('action') && lotEval(x, li).ok && lotProblem(x) && _blank(jsProp(x, 'action'))) {
        final m = 'Lot / range $name: write the action taken';
        amMissing.add(m);
        note(lk, sk, 'missing', m);
      }
      if (fields.contains('permits') && jsProp(x, 'permits') == 'no') {
        final f = LotFinding(sk, 'Lot / range $name: permits / removal certificates not present');
        lotFindings.add(f);
        note(lk, sk, 'warn', f.text);
      }
      if (fields.contains('procedures') && jsProp(x, 'procedures') == 'no') {
        final f = LotFinding(sk, 'Lot / range $name: ante-mortem procedures not followed correctly');
        lotFindings.add(f);
        note(lk, sk, 'warn', f.text);
      }
    }
  }
  for (final ni in am.where((i) => jsProp(i, 'kind') == 'notifiable')) {
    final nk = _key(ni);
    final sk = slotKey(nk, 1);
    final v = values[sk];
    if (!jsTruthy(v) || _blank(jsProp(v, 'status'))) {
      const m = 'answer the notifiable-disease question';
      amMissing.add(m);
      note(nk, sk, 'missing', m);
    } else if (jsProp(v, 'status') != 'none' && _blank(jsProp(v, 'disease'))) {
      const m = 'name the disease';
      amMissing.add(m);
      note(nk, sk, 'missing', m);
    } else {
      note(nk, sk, jsProp(v, 'status') == 'none' ? 'ok' : 'warn',
          jsProp(v, 'status') == 'none' ? '' : 'Notifiable disease ${jsString(jsProp(v, 'status'))}: ${jsTrim(jsString(jsProp(v, 'disease')))}');
    }
  }
  return MorningEvaluation(
    fails: fails,
    missing: missing,
    amMissing: amMissing,
    photoWanted: photo,
    amProblems: problems,
    hints: hints,
    lotFindings: lotFindings,
    shortReadings: shortReadings,
    complete: missing.isEmpty && amMissing.isEmpty,
  );
}

// ---------- R7, R8 ----------

/// R7, R8: null when the decision may be recorded, else the server's refusal code
/// ('unknown_verdict' | 'decision_incomplete' | 'reasons_required'). [verdict] is 'may' or 'not'.
/// Louis, 14 Nov 2026 (addendum 08, Q4, R24): a failed Critical form item does NOT block MAY (as on the server).
String? decideCheck(String? verdict, String? reasons, MorningEvaluation ev) {
  if (verdict != 'may' && verdict != 'not') return 'unknown_verdict';
  if (verdict == 'may' && !ev.complete) return 'decision_incomplete'; // a stop is never refused for missing answers (Codex r2 D)
  final has = !_blank(reasons);
  if (verdict == 'not' && !has) return 'reasons_required';
  if (verdict == 'may' && ev.fails.isNotEmpty && !has) return 'reasons_required';
  return null;
}

// ---------- R12: the same canonical text as the server (sorted keys, no spaces, raw unicode) ----------

Map<String, String>? _canonValue(Object? item, Object? v) {
  if (v == null) return null;
  final kind = jsProp(item, 'kind');
  if (kind == 'reading') {
    final (rv, err) = parseReading(jsProp(v, 'value'), storedMaxDecimals);
    final out = <String, String>{'value': err != null ? '!${jsTrim(jsString(jsProp(v, 'value') ?? ''))}' : rv!};
    if (jsTruthy(jsProp(item, 'number_required'))) out['number'] = jsTrim(jsString(jsProp(v, 'number') ?? ''));
    return out;
  }
  if (kind == 'lot') {
    if (jsTruthy(jsProp(v, 'removed'))) return {'removed': 'yes'};
    final o = <String, String>{};
    for (final k in [..._lotBase, ..._lotFields(item)]) {
      final ks = jsString(k);
      o[ks] = jsTrim(jsString(jsProp(v, ks) ?? ''));
    }
    return o;
  }
  if (kind == 'notifiable') {
    return {'status': jsString(jsProp(v, 'status') ?? ''), 'disease': jsTrim(jsString(jsProp(v, 'disease') ?? ''))};
  }
  return {'answer': jsString(jsProp(v, 'answer') ?? '')};
}

/// Python json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":")) for strings, lists and maps (null allowed).
String canonicalJson(Object? o) {
  if (o == null) return 'null';
  if (o is List) return '[${o.map(canonicalJson).join(',')}]';
  if (o is Map) {
    final keys = o.keys.map((k) => jsString(k)).toList()..sort();
    final byText = {for (final k in o.keys) jsString(k): o[k]};
    return '{${keys.map((k) => '${jsJsonString(k)}:${canonicalJson(byText[k])}').join(',')}}';
  }
  if (o is String) return jsJsonString(o);
  throw ArgumentError('canonicalJson: strings, arrays and objects only');
}

/// R12: the canonical text of what the decision is made on (the server hashes the same text).
String canonicalFacts(Map form, Object? chillers, Map values) => _canonicalFacts(form, chillers, values, evaluate(form, chillers, values));

// [ev] must be evaluate(form, chillers, values) (the same inputs): the text is then exactly canonicalFacts'.
String _canonicalFacts(Map form, Object? chillers, Map values, MorningEvaluation ev) {
  final facts = <List<Object?>>[];
  for (final item in _items(form)) {
    final k = _key(item);
    List<num> slots;
    if (jsProp(item, 'group_key') == 'per_chiller') {
      final nc = jsNumber(chillers);
      final len = (nc.isNaN || nc <= 0) ? 0 : (nc.isInfinite ? 0 : nc.floor());
      slots = [for (var i = 1; i <= len; i++) i];
    } else {
      slots = slotsOf(values, k);
      if (slots.isEmpty) slots = [1];
    }
    for (final s in slots) {
      final cv = _canonValue(item, values[slotKey(k, s)]);
      if (cv != null) facts.add([k, _slotText(s), cv]);
    }
  }
  final body = <Object?>[ev.fails, ev.missing, ev.amMissing, facts];
  // form v2: the day's pinned numbers are part of what was decided (R12, R19); v1 days have none.
  final st = form['settings'];
  if (st != null) {
    body.add(st is Map ? {for (final e in st.entries) jsString(e.key): jsString(e.value)} : <String, String>{});
  }
  return canonicalJson(body);
}

/// The day's fingerprint (`facts_hash`): lower-case hex SHA-256 of the UTF-8 [canonicalFacts]. Send it as `phone_facts_hash`
/// with `decision.record` and as `facts_hash` with `morning.close`. [form] must carry the day's settings for a v2 day
/// (see [formForDay] / [formWithDaySettings]).
String morningFingerprint(Map form, Object? chillers, Map values) {
  assert(PerfCounters.bump('rules.fingerprint'));
  return sha256.convert(utf8.encode(canonicalFacts(form, chillers, values))).toString();
}

/// [morningFingerprint] when the evaluation of the same inputs is already at hand ([ev] = evaluate(form, chillers, values)): the same
/// fingerprint byte for byte, without evaluating the Morning a second time.
String morningFingerprintWith(Map form, Object? chillers, Map values, MorningEvaluation ev) {
  assert(PerfCounters.bump('rules.fingerprint'));
  return sha256.convert(utf8.encode(_canonicalFacts(form, chillers, values, ev))).toString();
}

// ---------- R13 / R14 ----------

class ProbeResult {
  final String outcome; // 'accepted' | 'rejected'
  final String? reason; // 'instruction_active' when rejected
  final List<String> warnings; // 'no_decision' | 'decision_out_of_date'
  const ProbeResult(this.outcome, this.reason, this.warnings);
}

/// R13/R14: may Production records be made? [latestVerdict] is 'may', 'not' or null.
ProbeResult productionProbe(String? latestVerdict, Object? stale) {
  if (latestVerdict == 'not') return const ProbeResult('rejected', 'instruction_active', []);
  if (latestVerdict == null) return const ProbeResult('accepted', null, ['no_decision']);
  return ProbeResult('accepted', null, jsTruthy(stale) ? const ['decision_out_of_date'] : const []);
}

// ---------- the text shown next to a reading as it is typed (app/phone/screens.js readingText) ----------

class ReadingText {
  final bool ok; // true = within the limit (green); false = not a number / too many decimals / out of limit (red)
  final String text;
  const ReadingText(this.ok, this.text);
}

/// The web's `readingText(raw, direction, limit, unit)`: null when nothing is typed. Uses the 2-decimal cap of a NEW reading.
ReadingText? readingText(Object? raw, String direction, Object? limit, String unit) {
  if (raw == null || jsTrim(jsString(raw)) == '') return null;
  final (rv, err) = parseReading(raw);
  if (err != null) return ReadingText(false, err == 'too_many_decimals' ? 'At most 2 decimals' : 'Not a number');
  final res = judge(rv, direction, limit);
  final lim = '${jsString(limit).replaceFirst('.', ',')} $unit ${direction == 'max' ? 'or below' : 'or more'}';
  final shown = rv!.replaceFirst('.', ',');
  return res == 'ok'
      ? ReadingText(true, 'OK: $shown $unit against the limit of $lim')
      : ReadingText(false, '${direction == 'max' ? 'OVER THE LIMIT' : 'NOT OK: below the limit'}: $shown $unit against $lim');
}

// ---------- the adapter for the UI (lib/core/services.dart) ----------

const Map<String, int> _rank = {'ok': 0, 'warn': 1, 'missing': 2, 'fail': 3};

/// What the adapter judges: the form (with the day's settings), the number of chillers and the answers.
class MorningInput {
  final Map form;
  final Object? chillers;
  final Map values;
  const MorningInput(this.form, this.chillers, this.values);
}

/// Implements [MorningRules] on top of the functions above.
///
/// `answers` may be EITHER the day's answers map (`item_key#slot` -> value object, optionally with a top-level `chillers`)
/// OR the whole local day (`DayRecord.data`, with `values`, `chillers`, `settings` and/or `server.settings_snapshot`). For a
/// day, the day's pinned settings are put on the form exactly as the web's formForDay does. When no chiller count is given,
/// `form['chillers']`, then [defaultChillers] (2, the web's default when the abattoir is unknown) is used.
class MorningRulesImpl implements MorningRules {
  final int defaultChillers;
  const MorningRulesImpl({this.defaultChillers = 2});

  MorningInput resolve(Map<String, dynamic> form, Map<String, dynamic> answers) {
    Map f = form;
    if (f['items'] == null && f['definition'] is Map && (f['definition'] as Map)['items'] is List) {
      f = {...(f['definition'] as Map), if (f.containsKey('settings')) 'settings': f['settings']};
    }
    if (answers['values'] is Map) {
      final s = daySettings(answers);
      if (s != null) f = {...f, 'settings': s};
      return MorningInput(f, answers['chillers'] ?? f['chillers'] ?? defaultChillers, answers['values'] as Map);
    }
    return MorningInput(f, answers['chillers'] ?? f['chillers'] ?? defaultChillers, answers);
  }

  /// The web's `ev` for these answers.
  MorningEvaluation evaluation(Map<String, dynamic> form, Map<String, dynamic> answers) {
    final i = resolve(form, answers);
    return evaluateWithSink(i.form, i.chillers, i.values, null);
  }

  List<RuleFinding> _collect(Map<String, dynamic> form, Map<String, dynamic> answers, bool perSlot) {
    final i = resolve(form, answers);
    final c = _Collector(perSlot);
    evaluateWithSink(i.form, i.chillers, i.values, c.add);
    return c.findings(i.form);
  }

  /// [evaluate], [slotFindings] and [decisionState] of the same form and answers, from ONE evaluation of the Morning (the results are
  /// exactly those of the three calls). The screens use it so a change of answer runs the rules once, not four times.
  ({List<RuleFinding> findings, List<RuleFinding> slotFindings, Map<String, dynamic> decision}) evaluateAll(
      Map<String, dynamic> form, Map<String, dynamic> answers) {
    final i = resolve(form, answers);
    final items = _Collector(false), slots = _Collector(true);
    final ev = evaluateWithSink(i.form, i.chillers, i.values, (k, s, lv, msg) {
      items.add(k, s, lv, msg);
      slots.add(k, s, lv, msg);
    });
    return (findings: items.findings(i.form), slotFindings: slots.findings(i.form), decision: _decisionState(i, ev));
  }

  /// One finding per form item (in form order), itemId = item_key, level = the worst of its slots:
  /// 'fail' (not in order) > 'missing' (still to answer) > 'warn' (a finding / check, never a stop) > 'ok'.
  @override
  List<RuleFinding> evaluate(Map<String, dynamic> form, Map<String, dynamic> answers) => _collect(form, answers, false);

  /// One finding per answered/judged slot, itemId = `item_key#slot` (or item_key for an item-level note such as
  /// "at least 5 readings"). Use it to colour each reading row, chiller and lot.
  List<RuleFinding> slotFindings(Map<String, dynamic> form, Map<String, dynamic> answers) => _collect(form, answers, true);

  /// The day's fingerprint for these answers ([morningFingerprint]).
  String fingerprint(Map<String, dynamic> form, Map<String, dynamic> answers) {
    final i = resolve(form, answers);
    return morningFingerprint(i.form, i.chillers, i.values);
  }

  /// [decideCheck] for these answers: null = may be recorded, else the refusal code.
  String? decideCode(Map<String, dynamic> form, Map<String, dynamic> answers, String verdict, String? reasons) =>
      decideCheck(verdict, reasons, evaluation(form, answers));

  /// The web's `canDecide`: the "Record the decision" button. [needsResolution] comes from the decision history (the latest
  /// decision is 'not' without a resolution: lib/phone/view.mjs `needsRes`), which is not a Morning rule.
  bool canDecide(Map<String, dynamic> form, Map<String, dynamic> answers, String verdict, String? reasons,
          {bool needsResolution = false}) =>
      decideCode(form, answers, verdict, reasons) == null && !(verdict == 'may' && needsResolution);

  /// What the decision buttons need:
  /// - `mayEnabled`: the "Slaughter MAY commence" button (web: disabled while incomplete);
  /// - `notEnabled`: always true (a stop may be recorded at any time, with reasons);
  /// - `mayNeedsReasons` (there are failed items) / `notNeedsReasons` (always);
  /// - `complete`, `fails`, `missing`, `am_missing`, `still_missing` (missing + am_missing, as shown), `hints`, `short_readings`,
  ///   `lot_findings`, `am_problems`, `photo_wanted`, `fingerprint`, `evaluation` (the web's ev as JSON).
  /// The record button must also pass [canDecide] (reasons text, and `needsResolution` from the decision history).
  @override
  Map<String, dynamic> decisionState(Map<String, dynamic> form, Map<String, dynamic> answers) {
    final i = resolve(form, answers);
    return _decisionState(i, evaluateWithSink(i.form, i.chillers, i.values, null));
  }

  Map<String, dynamic> _decisionState(MorningInput i, MorningEvaluation ev) {
    final j = ev.toJson();
    return {
      'complete': ev.complete,
      'mayEnabled': ev.complete,
      'notEnabled': true,
      'mayNeedsReasons': ev.fails.isNotEmpty,
      'notNeedsReasons': true,
      'fails': j['fails'],
      'missing': j['missing'],
      'am_missing': j['am_missing'],
      'still_missing': [...ev.missing, ...ev.amMissing],
      'hints': j['hints'],
      'short_readings': j['short_readings'],
      'lot_findings': j['lot_findings'],
      'am_problems': j['am_problems'],
      'photo_wanted': j['photo_wanted'],
      'fingerprint': morningFingerprintWith(i.form, i.chillers, i.values, ev),
      'evaluation': j,
    };
  }
}

/// Gathers the judgements of one evaluation into findings: per item (the worst of its slots) or per slot.
class _Collector {
  final bool perSlot;
  final order = <String>[];
  final level = <String, String>{};
  final msgs = <String, List<String>>{};
  _Collector(this.perSlot);

  void add(String itemKey, String? slot, String lv, String msg) {
    final id = perSlot ? (slot ?? itemKey) : itemKey;
    if (!level.containsKey(id)) {
      order.add(id);
      level[id] = lv;
      msgs[id] = [];
    }
    final r = _rank[lv]!, cur = _rank[level[id]]!;
    if (r > cur) {
      level[id] = lv;
      msgs[id] = [];
    }
    if (r >= cur && msg.isNotEmpty && !msgs[id]!.contains(msg)) msgs[id]!.add(msg);
  }

  List<RuleFinding> findings(Map form) {
    final out = <RuleFinding>[];
    if (perSlot) {
      for (final id in order) {
        out.add(RuleFinding(itemId: id, level: level[id]!, message: msgs[id]!.join('; ')));
      }
      return out;
    }
    for (final item in _items(form)) {
      final k = _key(item);
      out.add(level.containsKey(k)
          ? RuleFinding(itemId: k, level: level[k]!, message: msgs[k]!.join('; '))
          : RuleFinding(itemId: k, level: 'ok', message: ''));
    }
    return out;
  }
}
