// Port of frontend/lib/phone/seen.mjs: what this phone has SEEN (first change wins, item 13). Every answer the phone shows keeps the
// ledger number of THAT answer (`day.shown`); `day.seenSeq` is the number the phone last asked the server at. Pure functions.
import 'dart:convert';

typedef Json = Map<String, dynamic>;

String _key(dynamic k, dynamic slot) => '$k#$slot';

/// The ledger number a new answer for k names, or null when the phone has asked the server nothing yet.
int? baseFor(Json? day, String k) {
  final shown = day?['shown'];
  if (shown is Map && shown[k] is int) return shown[k] as int;
  final s = day?['seenSeq'];
  return s is int ? s : null;
}

/// The `shown` map with k's number fixed at the one the answer is typed against (the FIRST typing wins).
Json markSeen(Json? day, String k, int? base) {
  final shown = <String, dynamic>{...((day?['shown'] as Map?) ?? const {})};
  if (base != null && !shown.containsKey(k)) shown[k] = base;
  return shown;
}

/// The server accepted this phone's own answer for k at ledger number seq. With [payload] (the entry.set payload) the accepted answer is
/// also kept in `day.accepted` ({k: {seq, v}}, v null = cleared), so a later refused answer can be rolled back to it ([rollBack]).
Json noteAccepted(Json day, String k, int seq, {Map? payload}) {
  final out = <String, dynamic>{...day, 'shown': {...((day['shown'] as Map?) ?? const {}), k: seq}};
  if (payload != null) {
    out['accepted'] = {...((day['accepted'] as Map?) ?? const {}), k: {'seq': seq, 'v': answerOf(payload)}};
  }
  return forgetResync(out, k);
}

/// The answer an entry.set payload carries (without item_key/slot), or null when it clears the slot. A Production entry carries its
/// answer in `data` (null = the row is removed).
Json? answerOf(Map payload) {
  if (payload['clear'] == true) return null;
  if (payload.containsKey('data') && isProductionPayload(payload)) {
    final d = payload['data'];
    return d is Map ? (jsonDecode(jsonEncode(d)) as Map).cast<String, dynamic>() : null;
  }
  return {for (final e in payload.entries) if (e.key != 'item_key' && e.key != 'slot' && e.key != 'clear') e.key.toString(): e.value};
}

bool isProductionPayload(Map payload) => (payload['item_key'] ?? '').toString().startsWith('prod.');

/// The server REFUSED this phone's Production entry for k: the phone shows again the last entry the server accepted for k (from this
/// phone, `day.accepted`), or no row when there is none. Production entries live in `day.prod` ({k: data}), apart from the Morning's
/// values, so the Morning's fingerprint and its merge never see them.
Json prodRollBack(Json day, String k) {
  final prod = <String, dynamic>{...((day['prod'] as Map?) ?? const {})};
  final acc = (day['accepted'] as Map?)?[k];
  if (acc is Map && acc['v'] is Map) {
    prod[k] = jsonDecode(jsonEncode(acc['v']));
  } else {
    prod.remove(k);
  }
  return {...day, 'prod': prod};
}

/// Whether the server's picture lists ALL the day's Production entries (`production_values` or `production.values`): then a key it
/// does not hold was removed. Production keys found only in `values` are taken as they are, never as the whole list.
bool prodValuesComplete(Map snap) =>
    snap['production_values'] is Map ||
    (snap['production'] is Map && ((snap['production'] as Map)['values'] is Map || (snap['production'] as Map)['values'] is List));

/// The server's record state gives `production.values` as a list of rows [{item_key, slot, data}] (the latest per item_key and slot,
/// removed rows left out); an older picture gave a map {"item_key#slot": data}. Both become the map.
Map<String, dynamic>? _prodRowsAsMap(Object? pv) {
  if (pv is Map) return pv.cast<String, dynamic>();
  if (pv is! List) return null;
  return {
    for (final r in pv)
      if (r is Map && r['item_key'] is String && r['slot'] is int) '${r['item_key']}#${r['slot']}': r['data'],
  };
}

/// The Production entries the server's picture of the day holds, as {k: data}, or null when the picture says nothing about them
/// (then nothing on the phone is changed by it). Read from `production_values` or `production.values`, or from Production keys found
/// in `values` (a value of the form {data: ...} is unwrapped; {data: null} = removed).
Map<String, dynamic>? prodValuesOf(Map snap) {
  final pv = _prodRowsAsMap(snap['production_values'] ?? (snap['production'] is Map ? (snap['production'] as Map)['values'] : null));
  Map<String, dynamic>? out;
  void take(Map m) {
    out ??= {};
    for (final e in m.entries) {
      final k = e.key.toString();
      if (!k.startsWith('prod.')) continue;
      var v = e.value;
      if (v is Map && v.containsKey('data') && v.length == 1) v = v['data'];
      out![k] = v is Map ? v.cast<String, dynamic>() : null;
    }
  }

  if (pv != null) take(pv);
  final sv = snap['values'];
  if (sv is Map && sv.keys.any((k) => k.toString().startsWith('prod.'))) take(sv);
  return out;
}

/// The "No ... condemned today" rows the server's production summary names by their row (`none_slot`), as {k: {line, species,
/// none: true}}, so another phone's "none" is shown here and can be undone (data null on that row). Read wherever the summary
/// (`production`) carries one: a map with `none_slot` beside its line and species (taken from the enclosing maps when not on it), its
/// kind from `item_key` / `kind` or from the key it sits under ('carcass...' / 'offal...'); also `carcass_none_slot` /
/// `offal_none_slot`. null when the picture has no production summary.
Map<String, dynamic>? prodNoneSlotsOf(Map snap) {
  final p = snap['production'];
  if (p is! Map) return null;
  final out = <String, dynamic>{};
  String? kindOf(Object? v) {
    final s = (v ?? '').toString();
    if (s.contains('carcass')) return 'prod.carcass_condemnation';
    if (s.contains('offal')) return 'prod.offal_condemnation';
    return null;
  }

  void walk(Object? node, int? line, String? species, String? kind) {
    if (node is List) {
      for (final x in node) {
        walk(x, line, species, kind);
      }
      return;
    }
    if (node is! Map) return;
    final l = node['line'] ?? node['line_no'];
    if (l is int) line = l;
    if (node['species'] is String) species = node['species'] as String;
    kind = kindOf(node['item_key']) ?? kindOf(node['kind']) ?? kind;
    void add(String? k, Object? slot) {
      if (k != null && slot is int && line != null && species != null) out['$k#$slot'] = {'line': line, 'species': species, 'none': true};
    }

    add(kind, node['none_slot']);
    add('prod.carcass_condemnation', node['carcass_none_slot']);
    add('prod.offal_condemnation', node['offal_none_slot']);
    for (final e in node.entries) {
      if (e.value is Map || e.value is List) walk(e.value, line, species, kindOf(e.key) ?? kind);
    }
  }

  walk(p, null, null, null);
  return out;
}

/// The server's "none" rows ([prodNoneSlotsOf]) into day.prod: a row the phone does not hold is shown; a "none" row this phone took
/// from the server earlier and the server no longer names (undone elsewhere) goes. Keys waiting to be sent are left alone.
Json mergeNoneSlots(Json day, Map<String, dynamic> server, Set<String> pendingKeys) {
  final prod = <String, dynamic>{...((day['prod'] as Map?) ?? const {})};
  for (final e in server.entries) {
    if (!pendingKeys.contains(e.key) && !prod.containsKey(e.key)) prod[e.key] = e.value;
  }
  for (final k in ((day['prodServerNone'] as List?) ?? const []).map((x) => x.toString())) {
    final cur = prod[k];
    if (!server.containsKey(k) && !pendingKeys.contains(k) && cur is Map && cur['none'] == true) prod.remove(k);
  }
  return {...day, 'prod': prod, 'prodServerNone': server.keys.toList()};
}

/// The server's picture without Production keys in its `values` (the Morning's merge, its fingerprint and its roll-back read only the
/// Morning's answers).
Map withoutProdValues(Map snap) {
  final sv = snap['values'];
  if (sv is! Map || !sv.keys.any((k) => k.toString().startsWith('prod.'))) return snap;
  return {...snap, 'values': {for (final e in sv.entries) if (!e.key.toString().startsWith('prod.')) e.key: e.value}};
}

/// A refresh of the Production entries: the server's entries the phone does not hold yet are shown; a key this phone has nothing
/// waiting for takes the server's entry; with [complete] (the picture lists them all, [prodValuesComplete]) a key the server no longer
/// holds is removed when the server had accepted it from this phone before (another phone or the website removed it). Keys waiting to
/// be sent are left alone. [server] from [prodValuesOf].
Json mergeProd(Json day, Map<String, dynamic> server, Set<String> pendingKeys, {bool complete = false}) {
  final prod = <String, dynamic>{...((day['prod'] as Map?) ?? const {})};
  final acc = (day['accepted'] as Map?) ?? const {};
  for (final e in server.entries) {
    if (pendingKeys.contains(e.key)) continue;
    if (e.value == null) {
      prod.remove(e.key);
    } else {
      prod[e.key] = e.value;
    }
  }
  if (complete) {
    for (final k in prod.keys.toList()) {
      if (!server.containsKey(k) && !pendingKeys.contains(k) && acc.containsKey(k)) prod.remove(k);
    }
  }
  return {...day, 'prod': prod};
}

/// k no longer needs the server's word at the next refresh (a new answer was typed or accepted).
Json forgetResync(Json day, String k) {
  final r = day['resync'];
  if (r is! List || !r.contains(k)) return day;
  return {...day, 'resync': [for (final x in r) if (x != k) x]};
}

/// The server REFUSED this phone's answer for k: the phone shows again the last answer the server accepted for k (the newer of the last
/// snapshot's and this phone's own accepted answer), or nothing when there is none, and the next snapshot is authoritative for k
/// (`day.resync`). Fix 26 Nov 2026: before, the refused answer stayed on screen and the phone's fingerprint differed from the server's.
Json rollBack(Json day, String k) {
  final server = day['server'] is Map ? day['server'] as Map : null;
  int? bestSeq;
  var has = false;
  dynamic best;
  if (server != null) {
    final sv = server['values'];
    final seq = _seqOf(server, k);
    if (sv is Map && sv.containsKey(k)) {
      has = true;
      best = sv[k];
    }
    bestSeq = seq is int ? seq : null;
  }
  final acc = (day['accepted'] as Map?)?[k];
  if (acc is Map && acc['seq'] is int && (bestSeq == null || (acc['seq'] as int) > bestSeq)) {
    bestSeq = acc['seq'] as int;
    has = acc['v'] != null;
    best = acc['v'];
  }
  final values = <String, dynamic>{...((day['values'] as Map?) ?? const {})};
  final shown = <String, dynamic>{...((day['shown'] as Map?) ?? const {})};
  if (has) {
    values[k] = best is Map ? jsonDecode(jsonEncode(best)) : best;
    if (bestSeq != null) {
      shown[k] = bestSeq;
    } else {
      shown.remove(k);
    }
  } else {
    values.remove(k);
    shown.remove(k);
  }
  final resync = [...((day['resync'] as List?) ?? const [])];
  if (!resync.contains(k)) resync.add(k);
  return {...day, 'values': values, 'shown': shown, 'resync': resync};
}

int _oldSeen(Json? day) => day?['seenSeq'] is int ? day!['seenSeq'] as int : 0;

dynamic _seqOf(Map snap, String k) {
  final vs = snap['value_seqs'];
  if (vs is Map && vs.containsKey(k)) return vs[k];
  return snap['last_chain_seq'];
}

dynamic _norm(dynamic v) {
  if (v is! Map) return v;
  final keys = v.keys.map((e) => e.toString()).toList()..sort();
  return {for (final k in keys) k: v[k] is String ? (v[k] as String).trim().replaceFirst(',', '.') : v[k]};
}

bool _same(dynamic a, dynamic b) => jsonEncode(_norm(a)) == jsonEncode(_norm(b));

/// A refresh: the server's answers the phone does not yet show (and has nothing waiting for) are shown; a DIFFERENT answer at a NEWER
/// number is shown with a note in `serverChanges` (QA defect 2). Untouched: pending keys, and held keys while a clash is open.
Json mergeSnapshot(Json day, Map snap, Set<String> pendingKeys, [Set<String> heldKeys = const {}]) {
  final values = <String, dynamic>{...((day['values'] as Map?) ?? const {})};
  final shown = <String, dynamic>{...((day['shown'] as Map?) ?? const {})};
  final changes = [...((day['serverChanges'] as List?) ?? const [])];
  final clashOpen = ((snap['held_count'] as num?) ?? 0) > 0;
  for (final k in values.keys) {
    if (shown[k] == null) shown[k] = _oldSeen(day); // Codex r2 B
  }
  final sv = (snap['values'] as Map?) ?? const {};
  final resync = {for (final k in ((day['resync'] as List?) ?? const [])) k.toString()};
  for (final e in sv.entries) {
    final k = e.key.toString();
    if (pendingKeys.contains(k) || resync.contains(k)) continue;
    if (!values.containsKey(k)) {
      values[k] = e.value;
      shown[k] = _seqOf(snap, k);
      continue;
    }
    final seq = _seqOf(snap, k);
    if (clashOpen && heldKeys.contains(k)) continue;
    if (seq is int && shown[k] is int && seq > (shown[k] as int) && !_same(values[k], e.value)) {
      changes.add({'k': k, 'from': values[k], 'to': e.value, 'seq': seq});
      values[k] = e.value;
      shown[k] = seq;
    }
  }
  // a refused answer of this phone (seen.rollBack): the server's word for k is taken as it is, whatever the numbers say
  final stillResync = <String>[];
  for (final k in resync) {
    if (pendingKeys.contains(k)) {
      stillResync.add(k);
    } else if (sv.containsKey(k)) {
      values[k] = sv[k];
      shown[k] = _seqOf(snap, k);
    } else {
      values.remove(k);
      shown.remove(k);
    }
  }
  var out = <String, dynamic>{...day, 'values': values, 'shown': shown, 'adopted': true, 'seenSeq': snap['last_chain_seq']};
  if (changes.isNotEmpty) out['serverChanges'] = changes;
  if (resync.isNotEmpty) out['resync'] = stillResync;
  if (snap['closed'] == true && (snap['redecision_allowed'] == true || snap['resign_due'] == true)) {
    final v = <String, dynamic>{...sv.cast<String, dynamic>()};
    out = {...out, 'values': v, 'shown': {for (final k in v.keys) k: _seqOf(snap, k)}};
  }
  return out;
}

/// D2: the server refused a decision/close/signature as OUT OF DATE: the server's answers become the phone's picture; this phone's
/// own answers still waiting to be sent stay on top.
Json adoptSnapshot(Json day, Map snap, List<Map> pendingEntries) {
  final values = <String, dynamic>{...(((snap['values'] as Map?) ?? const {}).cast<String, dynamic>())};
  final shown = <String, dynamic>{for (final k in values.keys) k: _seqOf(snap, k)};
  for (final m in pendingEntries) {
    final p = Map<String, dynamic>.from((m['payload'] as Map?) ?? const {});
    final ik = p.remove('item_key');
    final slot = p.remove('slot');
    final clear = p.remove('clear');
    if (ik == null || slot == null || ik.toString().startsWith('prod.')) continue; // Production entries are kept in day.prod
    final k = _key(ik, slot);
    if (clear == true) {
      values.remove(k);
    } else {
      values[k] = p;
    }
    final own = (day['shown'] as Map?)?[k];
    shown[k] = own ?? _oldSeen(day);
  }
  return {...day, 'values': values, 'shown': shown, 'seenSeq': snap['last_chain_seq']};
}
