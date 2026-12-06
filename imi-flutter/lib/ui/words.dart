// Plain words and box limits for the screens: a port of frontend/lib/phone/words.mjs and limits.mjs (display only; the rules
// themselves live behind MorningRules and on the server).
import '../core/services.dart';

/// The longest text the server accepts in each box (backend/ledger/sync.py), counted in characters (code points).
class Limits {
  static const shift = 32;
  static const number = 20;
  static const value = 40;
  static const lot = 40;
  static const disease = 100;
  static const text = 4000;
  static const lotSpeciesOther = 60;
  static const lotDefects = 1000;
  static const lotAction = 1000;
  static const caAction = 2000;
  static const caPerson = 120;
  static const recipient = 200;
  static const clause = 120;
}

int textLength(String? s) => (s ?? '').runes.length;
bool tooLong(String? s, int max) => textLength(s) > max;
String clip(String? s, int max) => String.fromCharCodes((s ?? '').runes.take(max));
String cutMessage(String what, int max) => '$what: at most $max characters. What you typed was cut to $max; check it.';

String _cap(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);

/// Computer hints and working notes that a form label or hint may carry; never shown.
final _hintNoise = RegExp(r" \((Yes = problem|McAuley's list)\)");

/// A form label as shown: hints removed, "Chiller: " dropped inside a chiller card when [inChiller], sentence case
/// ("Chiller: clean?" -> "Clean?").
String displayLabel(String label, {bool inChiller = false}) {
  var s = label.replaceAll(_hintNoise, '').trim();
  if (inChiller) s = s.replaceFirst(RegExp(r'^Chiller: '), '');
  return _cap(s);
}

/// A line from the rules (a finding, a missing item, a hint) as shown: hints removed, sentence case, also after "Name: ".
String displayLine(String line) {
  final s = _cap(line.replaceAll(_hintNoise, '').trim());
  return s.replaceAllMapped(RegExp(r': ([a-z])'), (m) => ': ${m[1]!.toUpperCase()}');
}

/// "pre.ster#2" -> "Sterilizer reading 2" (the form's own label; the row number when an item has more than one row).
String answerName(Map<String, dynamic>? form, String k) {
  final parts = k.split('#');
  final itemKey = parts.first;
  final slot = parts.length > 1 ? int.tryParse(parts[1]) : null;
  final items = (form?['items'] as List?)?.cast<Map>() ?? const <Map>[];
  Map? it;
  for (final i in items) {
    if (i['item_key'] == itemKey) it = i;
  }
  final label = it != null
      ? it['label'].toString().replaceAll(' (Yes = problem)', '').replaceAll(RegExp(r'\?$'), '')
      : 'An answer';
  final many = it != null
      ? (it['group_key'] == 'per_chiller' || ((it['repeat_max'] ?? 1) as num) > 1 || itemKey == 'am.lot')
      : (slot ?? 0) > 1;
  if (it != null && it['group_key'] == 'per_chiller') return 'Chiller $slot: ${_cap(label.replaceFirst(RegExp(r'^Chiller: '), ''))}';
  if (itemKey == 'am.lot') return 'Ante-mortem lot $slot';
  if (it != null && it['kind'] == 'notifiable') return 'Notifiable disease';
  return many && slot != null ? '$label $slot' : label;
}

/// A stored value ({answer} / {number, value} / {value} / {status, disease} / a lot) in plain words.
String answerText(dynamic v) {
  if (v == null) return 'no answer';
  if (v is! Map) return v.toString();
  if (v.containsKey('answer')) return _cap(v['answer'].toString());
  if (v.containsKey('status')) {
    final d = (v['disease'] ?? '').toString();
    return v['status'] == 'none' ? 'None' : '${_cap(v['status'].toString())}${d.isNotEmpty ? ': $d' : ''}';
  }
  if (v.containsKey('lot')) return '${v['lot'] ?? 'lot'} (inspected ${_or(v['insp'])}, fit ${_or(v['fit'])})';
  if (v.containsKey('number') && v.containsKey('value')) {
    return 'number ${_or(v['number'])}, reading ${_or(decComma(v['value']))}';
  }
  if (v.containsKey('value')) return decComma(v['value']);
  return 'changed';
}

String _or(dynamic x) {
  final s = (x ?? '').toString();
  return s.isEmpty ? '-' : s;
}

/// R1 of the rules, for showing a result while typing: a number with at most [maxDecimals] decimals, as normalised text, or an error code.
(String?, String?) parseReading(String? text, {int maxDecimals = 2}) {
  if (text == null) return (null, 'empty');
  var c = text.trim();
  if (c.isEmpty) return (null, 'empty');
  c = c.replaceAll('−', '-').replaceAll('–', '-');
  if (','.allMatches(c).length == 1 && !c.contains('.')) c = c.replaceFirst(',', '.');
  if (!RegExp(r'^-?\d+(\.\d+)?$').hasMatch(c)) return (null, 'not_a_number');
  final neg = c.startsWith('-');
  final body = neg ? c.substring(1) : c;
  final bits = body.split('.');
  var whole = bits[0];
  var frac = bits.length > 1 ? bits[1] : '';
  if (frac.length > maxDecimals) return (null, 'too_many_decimals');
  whole = whole.replaceFirst(RegExp(r'^0+'), '');
  if (whole.isEmpty) whole = '0';
  if (whole.length > 15) return (null, 'not_a_number');
  frac = frac.replaceFirst(RegExp(r'0+$'), '');
  var out = whole + (frac.isNotEmpty ? '.$frac' : '');
  if (neg && out != '0') out = '-$out';
  return (out, null);
}

/// Exact decimal comparison on text (no floats): -1, 0 or 1.
int cmpDec(String a, String b) {
  ({bool neg, String w, String f}) norm(String x) {
    var c = x.trim();
    final neg = c.startsWith('-');
    if (neg) c = c.substring(1);
    final p = c.split('.');
    var w = p[0].replaceFirst(RegExp(r'^0+'), '');
    if (w.isEmpty) w = '0';
    final f = (p.length > 1 ? p[1] : '').replaceFirst(RegExp(r'0+$'), '');
    return (neg: neg && !(w == '0' && f.isEmpty), w: w, f: f);
  }

  final x = norm(a), y = norm(b);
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

/// 'ok' or 'out' for a reading against its limit (direction 'max' or 'min').
String judge(String value, String direction, String limit) {
  final c = cmpDec(value, limit);
  if (direction == 'max') return c <= 0 ? 'ok' : 'out';
  return c >= 0 ? 'ok' : 'out';
}

/// A number as the design, the website and the server's ledger words show it: a decimal comma (25,9). Typed numbers may use either.
String numText(dynamic n) => decComma(n);

/// A stored number or number text ("84.5") with a decimal comma ("84,5"); anything that is not a plain number is left as it is.
String decComma(dynamic v) {
  final s = (v ?? '').toString();
  return RegExp(r'^[−-]?\d+\.\d+$').hasMatch(s) ? s.replaceFirst('.', ',') : s;
}

/// The line under a reading, as the web phone shows it. null = nothing to say yet.
({bool ok, String text})? readingText(String? raw, String direction, dynamic limit, String unit) {
  if (raw == null || raw.trim().isEmpty) return null;
  final (n, err) = parseReading(raw);
  if (err != null) return (ok: false, text: err == 'too_many_decimals' ? 'At most 2 decimals' : 'Not a number');
  final lim = '${direction == 'max' ? 'limit' : 'at least'} ${numText(limit)} $unit';
  final shown = numText(n);
  return judge(n!, direction, limit.toString()) == 'ok'
      ? (ok: true, text: 'OK: $shown $unit ($lim)')
      : (ok: false, text: '${direction == 'max' ? 'Over the limit' : 'Below the limit'}: $shown $unit ($lim)');
}

/// hh:mm of an ISO time (as stored by the services), or the text as is.
String hhmm(dynamic iso) {
  if (iso == null) return '';
  final s = iso.toString();
  final d = DateTime.tryParse(s);
  if (d == null) return s;
  final l = d.toLocal();
  return '${l.hour.toString().padLeft(2, '0')}:${l.minute.toString().padLeft(2, '0')}';
}

/// Today's date (yyyy-mm-dd) in South Africa (UTC+2, no daylight saving).
String todaySa([DateTime? now]) {
  final t = (now ?? DateTime.now()).toUtc().add(const Duration(hours: 2));
  return '${t.year.toString().padLeft(4, '0')}-${t.month.toString().padLeft(2, '0')}-${t.day.toString().padLeft(2, '0')}';
}

/// Plain sentences for the server's refusal codes (frontend/lib/phone/outbox.mjs REASON_TEXT) plus the four codes the web phone
/// showed raw (contract 3.3): signature_required, no_decision, record_not_closed, nothing_to_correct.
const Map<String, String> reasonText = {
  'signature_required': 'Sign with your finger first, then try again.',
  'no_decision': 'There is no decision yet: record "Slaughter MAY commence" or "may NOT commence" first.',
  'record_not_closed': 'The day is not closed yet, so this cannot be done. Close the day first.',
  'nothing_to_correct': 'There is nothing to correct: the answer is already the same.',
  'car_out_of_date': 'The CAR changed on the server since it was shown. Look at it again and sign again.',
  'due_date_required': 'A CAR cannot be issued without the date it must be corrected.',
  'due_date_fixed': 'The due date set at raise is not changed at issue.',
  'own_car': 'This CAR is directed at you: another inspector must do this.',
  'recipient_required': 'Choose the recipient type and type the recipient.',
  'already_issued': 'This CAR was already issued.',
  'nc_unknown': 'FSA has not received this non-conformance yet.',
  'car_withdrawn': 'This CAR was withdrawn by the regional manager or the IMI manager.',
  'not_a_number': 'The reading is not a number.',
  'too_many_decimals': 'The reading has more than 2 decimals.',
  'unknown_item': 'This question is not on the form of this day.',
  'form_version_not_accepted': 'The form on this device is out of date. Open the app with signal to update it.',
  'missing_prerequisite': 'Something this needs has not been recorded yet.',
  'decision_incomplete': 'The decision cannot be recorded: something is still missing.',
  'reasons_required': 'Reasons are required.',
  'needs_resolution': 'Record what was resolved first.',
  'resolution_not_applicable': 'There is no "may NOT commence" to resolve.',
  'instruction_active': 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.',
  'record_closed': 'This day is closed. Ask the regional manager for a correction.',
  'decision_out_of_date':
      'Not recorded: the server has newer answers than this device showed. They are shown now. Check them, then try again.',
  'not_permitted': 'You are not allowed to do this.',
  'wrong_abattoir': 'This abattoir is not yours.',
  'dependency_unknown': 'This day is not open on the server yet.',
  'wrong_date': "Only today's day can be opened.",
  'bad_slot': 'There is no such chiller or row.',
  'bad_answer': 'That answer is not one of the choices.',
  'malformed': 'The server could not read what this device sent.',
  'refused_by_database': 'The server refused this.',
  'notifiable_cannot_be_cleared': 'A raised notifiable disease cannot be set back to none.',
  'client_too_old': 'This app version is too old. Ask the IMI office for the new version.',
  'not_a_vet': 'That vet is not on the vet list of this abattoir. Pick the vet from the list.',
  'not_a_detention': 'FSA does not know this detained carcass (yet). Send the detained carcass first, then the decision.',
  'paper_signed_required': 'Say whether the vet signed the paper certificate.',
  'portion_required': 'Partially condemned: say which portion was condemned.',
  'network': 'No signal. It is saved on this device and sent when there is signal.',
};

/// Codes that mean "the sign-in is no longer valid": the app goes back to Sign in.
bool isAuthRefusal(String code) => const {'auth', 'unauthorized', 'forbidden', '401', '403', 'signed_out', 'token_expired'}.contains(code);

/// The plain sentence for an error from the services. A known refusal code wins over a raw message that is only the code.
String plainError(Object e) {
  if (e is ImiException) {
    final t = reasonText[e.code];
    if (t != null && (e.message.trim().isEmpty || e.message == e.code)) return t;
    return e.message.trim().isNotEmpty ? e.message : (t ?? 'Something went wrong (${e.code}).');
  }
  return 'Something went wrong. Try again. If it keeps happening, call the regional manager.';
}
