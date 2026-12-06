// Port of frontend/lib/phone/outbox.mjs (design 03, sections 4 and 5). Pure logic: no storage, no network, no clock.
// A message stays here until the server has ANSWERED it (accepted, held or rejected). A rejected message is never dropped and never
// retried: it goes to the needs-attention list with a plain sentence. Urgent messages go first, never ahead of their own record's earlier
// messages. A stored message is resent UNCHANGED (the server hashes the whole message: any change = message_id_reused).
import 'dart:convert';

import 'seen.dart' as seen;

const int maxBatch = 20;

const Map<String, String> reasonText = {
  'car_out_of_date': 'The CAR changed on the server since it was shown. Look at it again and sign again.',
  'due_date_required': 'A CAR cannot be issued without the date it must be corrected.',
  'due_date_fixed': 'The due date set at raise is not changed at issue.',
  'recipient_type_changed': 'This CAR was raised against FSA staff: it is issued to the same FSA staff member, never to another recipient.',
  'own_car': 'This CAR is directed at you: another inspector must do this.',
  'recipient_required': 'Choose the recipient type and type the recipient.',
  'already_issued': 'This CAR was already issued.',
  'nc_unknown': 'FSA does not know this non-conformance (yet).',
  'car_issued': 'The CAR is already issued: only the regional manager can change its due date now.',
  'car_withdrawn': 'This CAR was withdrawn by the regional manager or the IMI manager.',
  'not_a_number': 'The reading is not a number.',
  'too_many_decimals': 'The reading has more than 2 decimals.',
  'unknown_item': 'This question is not on the form of this day.',
  'form_version_not_accepted': 'The form on this phone is out of date. Open the page with signal to update it.',
  'missing_prerequisite': 'Something this needs was not recorded first.',
  'decision_incomplete': 'The decision cannot be recorded: something is still missing.',
  'reasons_required': 'Reasons are required.',
  'facts_hash_required':
      'The decision could not be checked against the server (the phone sent no fingerprint). Open the Morning again and record it again.',
  'needs_resolution': 'Record what was resolved first.',
  'resolution_not_applicable': 'There is no "may NOT commence" to resolve.',
  'instruction_active': 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.',
  'record_closed': 'This day is closed. Ask the regional manager for a correction.',
  'resign_not_due': 'There is nothing to sign again yet: record the decision again first.',
  'already_signed_again': 'The Morning was already signed again.',
  'decision_out_of_date':
      "NOT recorded: the server holds other answers than this phone showed. The phone now shows the server's answers. Look at them, then do it again.",
  'not_permitted': 'You are not allowed to do this.',
  'wrong_abattoir': 'This abattoir is not yours.',
  'message_id_reused': 'This message clashed with another one. Enter it again.',
  'dependency_unknown': 'The day was not opened on the server yet.',
  'record_id_mismatch': 'The day number does not match. Open the day again.',
  'wrong_date': 'The date is not today.',
  'bad_slot': 'There is no such chiller or row.',
  'bad_answer': 'That answer is not one of the choices.',
  'malformed': 'The phone sent something the server could not read.',
  'unknown_message_type': 'The server does not know this kind of message.',
  'refused_by_database': 'The server refused this.',
  'hold_not_open': 'That line hold is not open.',
  'notifiable_cannot_be_cleared': 'A raised notifiable disease cannot be set back to none.',
  'ca_not_applicable': 'A corrective action is recorded only on a reading the server judged NOT OK.',
  'ca_missing': 'Write the corrective action and the person responsible (and record it before you sign it off).',
  'signoff_done': 'This corrective action was already signed off.',
  'no_disease_reported': 'Record the suspected or confirmed disease first.',
  'notified_time_required': 'Type the time it was done.',
  'notified_time_in_future': 'That time is in the future. Type the time it was done.',
  'cases_exceed_batch': 'The cases are more than the batch size.',
  'bad_number': 'Whole numbers only (0 or more).',
  // codes the server sends that the web phone's table lacks (coordinator, 26 Nov 2026)
  'signature_required': 'Sign with your finger before you close or sign again.',
  'no_decision': 'Record the Morning decision first.',
  'record_not_closed': 'The Morning is not closed yet, so there is nothing to correct after the close.',
  'nothing_to_correct': 'There is nothing to correct: the answer is already so.',
  // the vet's decision on a detained carcass (ledger/vet.py R28)
  'not_a_vet': 'That vet is not on the vet list of this abattoir. Pick the vet from the list.',
  'not_a_detention': 'FSA does not know this detained carcass (yet). Send the detained carcass first, then the decision.',
  'paper_signed_required': 'Say whether the vet signed the paper certificate.',
  'portion_required': 'Partially condemned: say which portion was condemned.',
};

/// words.mjs refusalSentence: which kind of thing was not accepted, and what to do.
const Map<String, String> _what = {
  'entry.set': 'This answer', 'day.open': 'Opening this day', 'decision.record': 'The decision', 'resolution.record': 'What was resolved',
  'nc.raise': 'The non-conformance', 'line.release': 'What was done about the Critical', 'morning.close': 'Closing the Morning',
  'morning.resign': 'The second signature', 'correction.request': 'The correction request', 'nc.issue': 'Issuing the CAR',
  'nc.reply': "The recipient's reply", 'nc.receipt': 'The receipt of the CAR', 'nc.check': 'The check on site', 'nc.due_change': 'The new due date',
  'vet.marked': "The vet's decision on the detained carcass",
};

/// What a Production entry is, in the refusal sentence ("This head count was NOT accepted by FSA. ...").
const Map<String, String> productionWhat = {
  'prod.count': 'This head count', 'prod.carcass_condemnation': 'This carcass condemnation',
  'prod.offal_condemnation': 'This offal condemnation', 'prod.post_mortem_done': 'The post-mortem answer',
  'prod.scheduled_check': 'This check', 'prod.stun_to_bleed': 'This stun-to-bleed sample', 'prod.bleeding': 'This bleeding-time sample',
  'prod.detained': 'This detained carcass', 'prod.notifiable': 'The notifiable disease answer (Production)',
  'prod.complete': '"Production complete"',
};
const Map<String, String> _do = {
  'malformed': 'It is too long or not in the right form. Type it again, shorter.',
  'too_many_decimals': 'A reading may have at most 2 decimals. Type it again.',
  'not_a_number': 'The reading is not a number. Type it again.',
  'bad_answer': 'That answer is not one of the choices. Choose again.',
  'dependency_unknown': "The day was not opened on FSA's side. Open the day again with signal.",
};

String refusalSentence(String? type, String? reasonCode, String? sentence, {String? itemKey}) {
  final what = (type == 'entry.set' ? productionWhat[itemKey] : null) ?? _what[type] ?? 'This';
  if (type == 'day.open' && reasonCode == 'malformed') {
    return 'Opening this day was NOT accepted by FSA (the shift name is too long or not in the right form). Nothing on this day reaches FSA: open a new day with a shorter shift name, and phone the regional manager about any stop.';
  }
  return '$what was NOT accepted by FSA. ${_do[reasonCode] ?? sentence ?? 'Phone the regional manager.'}';
}

typedef Json = Map<String, dynamic>;

Json _copy(Map m) => (jsonDecode(jsonEncode(m)) as Map).cast<String, dynamic>();
List<Json> _copyList(dynamic xs) => xs is List ? [for (final x in xs) if (x is Map) _copy(x)] : <Json>[];

bool isUrgent(Map msg) {
  final p = (msg['payload'] as Map?) ?? const {};
  if (msg['type'] == 'decision.record') return p['verdict'] == 'not';
  if (msg['type'] == 'nc.raise') return p['level'] == 'Critical';
  if (msg['type'] == 'entry.set') {
    // A Production entry carries its answer in `data` (Production build spec, 29 Nov 2026).
    final d = p['data'] is Map ? p['data'] as Map : p;
    return (p['item_key'] == 'am.notifiable' || p['item_key'] == 'prod.notifiable') && (d['status'] == 'suspected' || d['status'] == 'confirmed');
  }
  return false;
}

class Outbox {
  List<Json> items = [];
  List<Json> needs = [];
  List<Json> held = [];
  String? lastReceived;
  int attempts = 0;
  bool single = false;

  /// owner: `p:<person_id>`; label: his display name. Both are the phone's own notes, never sent (see [wire]).
  Json add(Json msg, [String? owner, String? label]) {
    final item = <String, dynamic>{...msg, 'urgent': isUrgent(msg)};
    if (owner != null) item['owner'] = owner;
    if (owner != null && label != null) item['ownerLabel'] = label;
    items.add(item);
    return item;
  }

  /// An independent snapshot (Codex r2 finding C): nothing is shared with the outbox it came from.
  Json toJson() => {'items': _copyList(items), 'needs': _copyList(needs), 'held': _copyList(held), 'lastReceived': lastReceived,
        'attempts': attempts, 'single': single};

  static Outbox fromJson(Map? o) {
    final ob = Outbox();
    if (o == null) return ob;
    ob.items = _copyList(o['items']);
    ob.needs = _copyList(o['needs']);
    ob.held = _copyList(o['held']);
    ob.lastReceived = o['lastReceived'] as String?;
    ob.attempts = (o['attempts'] as num?)?.toInt() ?? 0;
    ob.single = o['single'] == true;
    return ob;
  }

  Outbox copy() => fromJson(toJson());
}

bool _mine(Map x, String? owner) => owner == null || x['owner'] == null || x['owner'] == owner;

List<Json> nextBatch(Outbox ob, {int max = maxBatch, String? owner}) {
  final items = ob.items.where((x) => _mine(x, owner)).toList();
  final urgentRecords = items.where((x) => x['urgent'] == true).map((x) => x['record_id']).toSet();
  final first = items.where((x) => urgentRecords.contains(x['record_id']));
  final rest = items.where((x) => !urgentRecords.contains(x['record_id']));
  return [...first, ...rest].take(ob.single ? 1 : max).toList();
}

/// The message as the server's fixed shape wants it: without the phone's own notes.
Json wire(Map item) {
  final m = Map<String, dynamic>.from(item);
  m.remove('owner');
  m.remove('ownerLabel');
  return m;
}

bool _sameKind(Map a, Map b) =>
    a['type'] == b['type'] &&
    a['record_id'] == b['record_id'] &&
    (a['type'] != 'entry.set' || ((a['payload'] as Map?) ?? const {})['item_key'] == ((b['payload'] as Map?) ?? const {})['item_key']);

void _setAside(Outbox ob, Json m, String? reasonCode) {
  for (final n in ob.needs) {
    if (n['notSent'] != true && n['resolved'] != true && _sameKind(n['message'] as Map, m)) n['resolved'] = true;
  }
  ob.needs.add({'message': m, 'reason_code': reasonCode, 'sentence': reasonText[reasonCode] ?? reasonCode, if (m['urgent'] == true) 'notSent': true});
}

Json _refusal(Map m, String? reasonCode) {
  final r = <String, dynamic>{'type': m['type'], 'message_id': m['message_id'], 'record_id': m['record_id'], 'reason_code': reasonCode};
  final p = m['payload'];
  if (m['type'] == 'entry.set' && p is Map) {
    r['item_key'] = p['item_key'];
    r['slot'] = p['slot'];
  }
  return r;
}

class SyncOutcome {
  final bool signIn;
  final bool retry;
  final List<Json>? results;
  final List<Json> refused;
  const SyncOutcome({required this.signIn, required this.retry, this.results, this.refused = const []});
}

/// res: (status, body) of POST /sync, status 0 = no answer. Changes [ob] in place.
/// Deviation from the web (coordinator, 26 Nov 2026): 403 also means "sign in again" (the device was cut off or the pass belongs to
/// another phone); the web phone retried it forever.
SyncOutcome applyResults(Outbox ob, List<Json> sent, int status, dynamic body) {
  if (status == 401 || status == 403) return const SyncOutcome(signIn: true, retry: false);
  if (status == 200 && body is Map && body['results'] is List) {
    final results = [for (final r in body['results'] as List) if (r is Map) r.cast<String, dynamic>()];
    final byId = {for (final r in results) r['message_id']: r};
    final done = <dynamic>{};
    final refused = <Json>[];
    for (final m in sent) {
      final r = byId[m['message_id']];
      if (r == null) continue;
      done.add(m['message_id']);
      final at = r['received_at'] as String?;
      if (at != null && (ob.lastReceived == null || at.compareTo(ob.lastReceived!) > 0)) ob.lastReceived = at;
      if (r['outcome'] == 'rejected') {
        _setAside(ob, m, r['reason_code'] as String?);
        refused.add(_refusal(m, r['reason_code'] as String?));
      } else {
        for (final n in ob.needs) {
          if (_sameKind(n['message'] as Map, m)) {
            if (n['notSent'] == true) n['notSent'] = false;
            n['resolved'] = true;
          }
        }
      }
      if (r['outcome'] == 'held') ob.held.add({'message': m, 'received_at': at});
    }
    ob.items = ob.items.where((x) => !done.contains(x['message_id'])).toList();
    ob.attempts = 0;
    if (sent.length == 1) ob.single = false;
    return SyncOutcome(signIn: false, retry: false, results: results, refused: refused);
  }
  if (status == 422 || status == 413) {
    if (sent.length > 1) {
      ob.single = true; // which one is it? send them again one at a time
      return const SyncOutcome(signIn: false, retry: false);
    }
    for (final m in sent) {
      _setAside(ob, m, 'malformed');
    }
    final ids = sent.map((x) => x['message_id']).toSet();
    ob.items = ob.items.where((x) => !ids.contains(x['message_id'])).toList();
    ob.single = false;
    return SyncOutcome(signIn: false, retry: false, refused: [for (final m in sent) _refusal(m, 'malformed')]);
  }
  ob.attempts += 1; // no answer, or 503: keep everything and try again later
  return const SyncOutcome(signIn: false, retry: true);
}

/// The wait before the next try after [attempt] failed calls: 2, 4, 8, 16, 32 s, then every 60 s.
Duration retryDelay(int attempt) {
  const s = [2, 4, 8, 16, 32];
  return Duration(seconds: attempt >= 1 && attempt <= s.length ? s[attempt - 1] : 60);
}

const Map<String, String> _already = {
  'resolution.record': 'resolution_not_applicable', 'line.release': 'hold_not_open', 'morning.close': 'record_closed',
};

List<Json> _mapList(dynamic l) => l is List ? [for (final x in l) if (x is Map) x.cast<String, dynamic>()] : <Json>[];

/// What the server REFUSED is not shown as done. Returns a NEW day (or the same one when nothing changed).
/// A refused answer is marked in `refusedEntries` (and stays in the "Not accepted" list) AND rolled back to the last answer the server
/// accepted (seen.rollBack), unless its key is in [keepValues] (a newer answer for it is still waiting to be sent).
Json? undoRefused(Json? day, List<Json> refused, {Set<String> keepValues = const {}}) {
  var d = day;
  for (final r in refused) {
    if (d == null || _already[r['type']] == r['reason_code']) continue;
    final id = r['message_id'];
    final type = r['type'];
    final decisions = _mapList(d['decisions']);
    final ncs = _mapList(d['ncs']);
    final corrections = _mapList(d['corrections']);
    if (type == 'decision.record' && decisions.any((x) => x['message_id'] == id && x['refused'] == null)) {
      d = {...d, 'decisions': [for (final x in decisions) x['message_id'] == id ? {...x, 'refused': r['reason_code']} : x]};
      final rd = d['redecided'];
      if (rd is Map && rd['message_id'] == id) d = {...d, 'redecided': null};
    } else if (type == 'resolution.record' && decisions.any((x) => x['resolution'] is Map && (x['resolution'] as Map)['message_id'] == id)) {
      d = {...d, 'decisions': [for (final x in decisions) (x['resolution'] is Map && (x['resolution'] as Map)['message_id'] == id) ? {...x, 'resolution': null} : x]};
    } else if (type == 'morning.close' && d['closed'] is Map && (d['closed'] as Map)['message_id'] == id) {
      d = {...d, 'closed': null};
    } else if (type == 'morning.resign' && d['resigned'] is Map && (d['resigned'] as Map)['message_id'] == id) {
      d = {...d, 'resigned': null};
    } else if (type == 'nc.raise' && ncs.any((x) => x['message_id'] == id && x['refused'] == null)) {
      d = {...d, 'ncs': [for (final x in ncs) x['message_id'] == id ? {...x, 'refused': r['reason_code']} : x]};
    } else if (type == 'entry.set' && r['item_key'] != null && r['slot'] != null) {
      final k = '${r['item_key']}#${r['slot']}';
      d = {...d, 'refusedEntries': {...((d['refusedEntries'] as Map?) ?? const {}), k: {'reason_code': r['reason_code'], 'message_id': id}}};
      if (!keepValues.contains(k)) d = r['item_key'].toString().startsWith('prod.') ? seen.prodRollBack(d, k) : seen.rollBack(d, k);
    } else if (type == 'vet.marked' && d['vetMarks'] is Map && (d['vetMarks'] as Map).values.any((x) => x is Map && x['message_id'] == id)) {
      d = {...d, 'vetMarks': {
        for (final e in (d['vetMarks'] as Map).entries)
          e.key.toString(): (e.value is Map && (e.value as Map)['message_id'] == id) ? {...(e.value as Map), 'refused': r['reason_code']} : e.value
      }};
    } else if (type == 'correction.request' && corrections.any((x) => x['message_id'] == id && x['refused'] == null)) {
      d = {...d, 'corrections': [for (final x in corrections) x['message_id'] == id ? {...x, 'refused': r['reason_code']} : x]};
    } else if (type == 'line.release' && ncs.any((x) => x['released'] is Map && (x['released'] as Map)['message_id'] == id)) {
      d = {...d, 'ncs': [for (final x in ncs) (x['released'] is Map && (x['released'] as Map)['message_id'] == id) ? {...x, 'released': null} : x]};
    }
  }
  return d;
}

/// The "Not accepted" lines still shown.
List<Json> shownNeeds(Outbox ob) => ob.needs.where((n) => n['resolved'] != true && n['cleared'] != true).toList();

/// "I have read these": every shown line is cleared EXCEPT a stop that was not sent.
Outbox clearRead(Outbox ob) {
  final o = ob.copy();
  o.needs = [for (final n in o.needs) n['notSent'] == true ? n : {...n, 'cleared': true}];
  return o;
}

/// Counts for SyncStatus: this person's own waiting messages and the shown refusals.
int pendingFor(Outbox ob, String? owner) => ob.items.where((x) => _mine(x, owner)).length;
