// Port of frontend/lib/phone/view.mjs (deriveMorning) and staff.mjs (the picklist cache). Pure functions.
// What the phone SHOWS about the decision, the holds and what can be resolved: the server's latest picture (`day.server`) with this
// phone's own not-yet-answered actions on top.

typedef Json = Map<String, dynamic>;

List<Json> _maps(dynamic l) => l is List ? [for (final x in l) if (x is Map) x.cast<String, dynamic>()] : <Json>[];

Json _fromServerDecision(Map sd) => {
      'verdict': sd['verdict'], 'reasons': sd['reasons'] ?? '', 'at': sd['decided_at'], 'message_id': sd['message_id'], 'fh': sd['facts_hash'],
      'decision_id': sd['decision_id'],
      'resolution': sd['resolution'] is Map ? {'text': (sd['resolution'] as Map)['text'], 'at': (sd['resolution'] as Map)['resolved_at']} : null,
      'fromServer': true, 'afterClose': sd['after_close'] == true,
    };

Json _fromServerHold(Map h) => {
      'message_id': h['nc_message_id'], 'hold_id': h['hold_id'], 'car_number': h['car_number'], 'area': h['area'],
      'description': h['description'], 'level': 'Critical', 'fromServer': true, 'byCorrection': h['opened_by_correction'] == true,
    };

bool _prodLocked(Json? latest, Map? server) {
  if (latest == null || latest['verdict'] != 'not') return false;
  if (latest['fromServer'] == true && server != null && server['instruction_active'] is bool) {
    final sdec = server['decision'];
    final resolvedHereOnly = latest['resolution'] != null && !(sdec is Map && sdec['resolution'] != null);
    if (!resolvedHereOnly) return server['instruction_active'] as bool;
    if (latest['afterClose'] != true) return true;
    final own = server['morning_outcome'];
    return own is Map && own['verdict'] == 'not';
  }
  return !(latest['afterClose'] == true && latest['resolution'] != null);
}

/// {decisions, latest, holds, waiting, needsRes, prodLocked, stale}. fh = the phone's current fingerprint of the day (or null).
Json deriveMorning(Json? day, String? fh) {
  final local = _maps(day?['decisions']).where((x) => x['refused'] == null && x['mirror'] != true).toList();
  final server = day?['server'] is Map ? (day!['server'] as Map) : null;
  final ncs = _maps(day?['ncs']).where((n) => n['refused'] == null).toList();
  Json? latest;
  List<Json> holds;
  List<Json> earlier;
  var waiting = <Json>[];
  if (server == null) {
    latest = local.isEmpty ? null : local.last;
    earlier = local.isEmpty ? [] : local.sublist(0, local.length - 1);
    holds = ncs.where((n) => n['level'] == 'Critical' && n['released'] == null).toList();
  } else {
    final acc = ((server['accepted_message_ids'] as List?) ?? const []).toSet();
    final pend = local.where((x) => !acc.contains(x['message_id'])).toList();
    final sd = server['decision'] is Map ? _fromServerDecision(server['decision'] as Map) : null;
    final top = pend.isEmpty ? null : pend.last;
    if (top != null && top['verdict'] == 'may' && sd != null && sd['verdict'] == 'not' && top['over'] != sd['message_id']) {
      waiting = [top];
      latest = sd;
    } else {
      latest = top ?? sd;
    }
    if (latest != null && latest['fromServer'] == true && latest['resolution'] == null) {
      final lid = latest['message_id'];
      final mirror = _maps(day?['decisions']).where((x) => x['message_id'] == lid && x['resolution'] != null && x['refused'] == null).firstOrNull;
      if (mirror != null) latest = {...latest, 'resolution': mirror['resolution']};
    }
    final notEarlier = waiting.map((x) => x['message_id']).toSet();
    earlier = local.where((x) => (latest == null || x['message_id'] != latest['message_id']) && !notEarlier.contains(x['message_id'])).toList();
    final released = ncs.where((n) => n['released'] != null).map((n) => n['message_id']).toSet();
    final fromServer = _maps(server['open_holds']).where((h) => !released.contains(h['nc_message_id'])).map(_fromServerHold);
    final pendingHere = ncs.where((n) => n['level'] == 'Critical' && n['released'] == null && n['mirror'] != true && !acc.contains(n['message_id']));
    holds = [...fromServer, ...pendingHere];
  }
  final l = latest;
  return {
    'decisions': [...earlier, ?l],
    'latest': l,
    'holds': holds,
    'waiting': waiting,
    'needsRes': l != null && l['verdict'] == 'not' && l['resolution'] == null,
    'prodLocked': _prodLocked(l, server),
    'stale': l != null && fh != null && l['fh'] != null && l['fh'] != fh,
  };
}

// ---------- staff.mjs (PICKLIST) ----------
const int staffListStaleDays = 7;
const Duration staffListRefresh = Duration(hours: 1);

/// What is kept of GET phone/fsa-people: per abattoir id, name and role only. A malformed answer is not kept (null).
Json? staffCacheFrom(dynamic body, String? login, int nowMs) {
  if (body is! Map || body['abattoirs'] is! Map) return null;
  final abattoirs = <String, dynamic>{};
  for (final e in (body['abattoirs'] as Map).entries) {
    if (e.value is! List) return null;
    abattoirs[e.key.toString()] = [
      for (final r in e.value as List)
        if (r is Map && r['person_id'] is String && r['display_name'] is String)
          {'person_id': r['person_id'], 'display_name': r['display_name'], 'role': r['role'] is String ? r['role'] : ''}
    ];
  }
  return {'login': login, 'person_id': body['person_id'] is String ? body['person_id'] : null, 'kept_at': nowMs, 'abattoirs': abattoirs};
}

bool staffNeedsRefresh(Map? cache, String? login, int nowMs) =>
    cache == null || cache['login'] != login || !(nowMs - ((cache['kept_at'] as num?) ?? 0) < staffListRefresh.inMilliseconds);
