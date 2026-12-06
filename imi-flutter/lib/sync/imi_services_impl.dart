// ImiServices on top of the Django API (lib/core/api_client.dart), a local store and an outbox: a port of the web phone page
// (frontend/app/phone/page.js) with outbox.mjs, commit.mjs, seen.mjs, ids.mjs, days.mjs, view.mjs, staff.mjs.
//
// Every change is saved on the phone FIRST, together with its outbox message, in ONE store transaction (commit.mjs); saves run one after
// the other and each is built when its turn comes, from what the store has confirmed. The sync sends only confirmed messages, only the
// signed-in person's own (days and unsent work are kept per owner 'p:<person_id>'), and resends a stored message unchanged.
//
// Gaps against the web phone (also in the agent report):
// - No claim of work kept by the OLDER web page under a login name (applyOwnerMap/legacyKey): a new native app has no such data.
// - setAnswer does not run the 2-decimal capture check (screens should use lib/rules parseReading before calling); the server refuses it.
// - closeDay without a signature cannot be sent (the server needs signature_png): it throws `signature_required`; use closeDaySigned.
import 'dart:async';
import 'dart:convert';

import 'package:connectivity_plus/connectivity_plus.dart';

import '../core/api_client.dart';
import '../core/config.dart';
import '../core/services.dart';
import '../rules/day_form.dart' as df;
import '../rules/morning_rules.dart' show evaluate, morningFingerprint;
import '../security/owner.dart' as own;
import 'ids.dart';
import 'outbox.dart';
import 'seen.dart' as seen;
import 'store.dart';
import 'view.dart' as view;

typedef Json = Map<String, dynamic>;

const int shiftMax = 32;
const String saveFailedText = 'This phone could not save your last change. Do it again; if it keeps happening, phone the regional manager.';

class _Change {
  final Outbox? outbox;
  final Map<String, Json>? days; // the VISIBLE days of the current person (merged back into his partition)
  final Json? extra; // other keys saved in the same transaction
  const _Change({this.outbox, this.days, this.extra});
}

class ImiServicesImpl implements ImiServices {
  final ApiClient api;
  final KvStore store;
  final DateTime Function() now;
  final bool autoSync;
  final Duration syncEvery;
  final Connectivity? _connectivity;

  ImiServicesImpl({ApiClient? api, KvStore? store, DateTime Function()? now, this.autoSync = true,
      this.syncEvery = const Duration(minutes: 1), Connectivity? connectivity})
      : api = api ?? ApiClient(),
        store = store ?? SqfliteKvStore(),
        now = now ?? DateTime.now,
        _connectivity = autoSync ? (connectivity ?? Connectivity()) : connectivity;

  Json? _auth; // {token, device_id, person: {display_name, person_id, login_hint}, roles, assignments}
  Json? _setup;
  Json? _form;
  Json _forms = {};
  Json _prodDefs = {}; // species group -> the production definition (GET production/definition), kept for offline use
  Map<String, Map<String, Json>> _allDays = {}; // owner key -> record id -> day
  Outbox _ob = Outbox();
  Json? _staffList;
  List<Json> _notes = [];
  bool _online = true;
  DateTime? _lastSync;
  String? _lastError;
  bool _flushing = false;
  bool _initDone = false;
  Future<void> _tail = Future.value();
  Timer? _retry;
  Timer? _periodic;
  StreamSubscription? _connSub;
  final _status = StreamController<SyncStatus>.broadcast();

  /// Bumped whenever what the screens read may have changed (see ImiServices.dataRevision).
  int _rev = 0;
  void _touch() => _rev++;
  @override
  int? get dataRevision => _rev;

  /// The last fingerprint per record id, with the day map and the form version map it was made from. Days and forms are never changed
  /// in place (every change makes a new map), so the same two maps give the same fingerprint: it is not worked out again.
  final Map<String, (Json, Object?, String?)> _fhCache = {};

  // ---------------- state helpers ----------------
  String? get _owner => own.ownerOf(_auth);
  String? get _token => _auth?['token'] as String?;

  /// The phone pass of the person signed in (null when nobody is), for the app update (lib/update/app_updater.dart), whose two files
  /// are fetched over the same pinned client ([api]) with the same headers.
  String? get pass => _token;
  List<String> get _abIds => [for (final a in ((_setup?['abattoirs'] as List?) ?? const [])) if (a is Map) a['abattoir_id'].toString()];
  Map<String, Json> get _visible => own.visibleDays(own.partitionFor(_allDays, _owner), _abIds);

  void _emit() {
    if (_status.isClosed) return;
    _lastStatus = SyncStatus(pending: pendingFor(_ob, _owner), refused: shownNeeds(_ob).length, lastSync: _lastSync, online: _online, lastError: _lastError);
    _status.add(_lastStatus!);
  }

  /// commit.mjs commitChange: one save at a time; the change is built when its turn comes; memory changes only after the store said yes.
  Future<bool> _commit(_Change? Function() build) {
    final c = Completer<bool>();
    _tail = _tail.then((_) async {
      try {
        c.complete(await _saveNow(build()));
      } catch (_) {
        if (!c.isCompleted) c.complete(false);
      }
    });
    return c.future;
  }

  Future<bool> _saveNow(_Change? ch) async {
    if (ch == null) return true;
    final writes = <String, dynamic>{...?ch.extra};
    Outbox? ob;
    Map<String, Map<String, Json>>? all;
    if (ch.outbox != null) {
      ob = ch.outbox!.copy();
      writes['outbox'] = ob.toJson();
    }
    if (ch.days != null && _owner != null) {
      final part = own.mergeVisible(own.partitionFor(_allDays, _owner), ch.days!, _abIds);
      all = own.withPartition(_allDays, _owner!, part);
      writes['daysBy'] = all;
    }
    if (writes.isEmpty) return true;
    try {
      await store.putMany(writes);
    } catch (_) {
      _lastError = saveFailedText;
      _emit();
      return false;
    }
    if (ob != null) _ob = ob;
    if (all != null) _allDays = all;
    if (_lastError == saveFailedText) _lastError = null;
    _touch();
    _emit();
    return true;
  }

  static Map<String, Map<String, Json>> _daysFrom(dynamic v) {
    final out = <String, Map<String, Json>>{};
    if (v is Map) {
      for (final e in v.entries) {
        if (e.value is Map) {
          out[e.key.toString()] = {
            for (final d in (e.value as Map).entries)
              if (d.value is Map) d.key.toString(): (d.value as Map).cast<String, dynamic>()
          };
        }
      }
    }
    return out;
  }

  // ---------------- init ----------------
  @override
  Future<void> init() async {
    if (_initDone) return;
    _initDone = true;
    // Every kept key in one read (one query on the device, the pass read from secure storage at the same time), not 8 in a row.
    final kept = await store.getMany(const ['auth', 'setup', 'form', 'forms', 'daysBy', 'outbox', 'staffList', 'notes', 'prodDefs']);
    final pd = kept['prodDefs'];
    _prodDefs = pd is Map ? pd.cast<String, dynamic>() : {};
    final a = kept['auth'];
    _auth = (a is Map) ? a.cast<String, dynamic>() : null;
    if (!own.signedIn(_auth)) _auth = null; // fix batch 8 (P2-A): a sign-in with no owner key is not one
    final su = kept['setup'];
    _setup = su is Map ? su.cast<String, dynamic>() : null;
    final fm = kept['form'];
    _form = fm is Map ? fm.cast<String, dynamic>() : null;
    final fs = kept['forms'];
    _forms = fs is Map ? fs.cast<String, dynamic>() : {};
    if (_form != null) _forms = {..._forms, _form!['form_version_id'].toString(): _form};
    _allDays = _daysFrom(kept['daysBy']);
    _ob = Outbox.fromJson(kept['outbox'] as Map?);
    final sl = kept['staffList'];
    _staffList = sl is Map ? sl.cast<String, dynamic>() : null;
    final nt = kept['notes'];
    _notes = nt is List ? [for (final x in nt) if (x is Map) x.cast<String, dynamic>()] : [];
    _touch();
    if (autoSync) _startBackground();
    _emit();
  }

  void _startBackground() {
    final c = _connectivity;
    if (c != null) {
      c.checkConnectivity().then((r) => _setOnline(r.any((x) => x != ConnectivityResult.none))).catchError((_) {});
      _connSub = c.onConnectivityChanged.listen((r) => _setOnline(r.any((x) => x != ConnectivityResult.none)));
    }
    _periodic = Timer.periodic(syncEvery, (_) {
      if (_online && _auth != null) {
        syncNow();
        unawaited(_maybeRefreshProfile()); // also when nothing is waiting to send (throttled to every 5 minutes)
      }
    });
    if (_auth != null) unawaited(_maybeRefreshProfile()); // on opening the app
  }

  void _setOnline(bool on) {
    final was = _online;
    _online = on;
    _emit();
    if (on && !was && _auth != null) syncNow();
  }

  /// Stops the timers (tests, app shutdown).
  Future<void> dispose() async {
    _retry?.cancel();
    _periodic?.cancel();
    await _connSub?.cancel();
    await _status.close();
  }

  // ---------------- sign-in ----------------
  Session? _sessionOf(Json? a) {
    if (a == null || !own.signedIn(a)) return null;
    final p = (a['person'] as Map).cast<String, dynamic>();
    return Session(
      personId: p['person_id']?.toString() ?? '',
      loginHint: p['login_hint']?.toString() ?? '',
      displayName: p['display_name']?.toString() ?? '',
      roles: [for (final r in (a['roles'] as List?) ?? const []) r.toString()],
      assignments: [for (final x in (a['assignments'] as List?) ?? const []) if (x is Map) x.cast<String, dynamic>()],
    );
  }

  @override
  Session? get session => _sessionOf(_auth);

  @override
  Future<Session> signIn(String login, String password) async {
    final r = await api.login(login, password);
    if (r.status != 200 || r.map['token'] is! String) throw signInRefusal(r);
    final b = r.map;
    final auth = <String, dynamic>{
      'token': b['token'], 'device_id': b['device_id'],
      'person': {'display_name': b['display_name'], 'person_id': b['person_id'], 'login_hint': b['login_hint']},
      'roles': b['roles'] ?? const [], 'assignments': b['assignments'] ?? const [],
    };
    final token = b['token'] as String;
    // The set-up, the form and the staff list do not depend on each other: fetched at the same time.
    final got = await Future.wait([api.setup(token), api.formCurrent(token), api.fsaPeople(token)]);
    final su = got[0], fm = got[1], staff = got[2];
    if (su.status != 200 || fm.status != 200) {
      throw ImiException(su.status == 0 || fm.status == 0 ? 'network' : 'setup_failed', 'Signed in, but the set-up could not be fetched. Try again.');
    }
    final form = fm.map;
    final forms = {..._forms, form['form_version_id'].toString(): form};
    final ok = await _commit(() => _Change(extra: {'auth': auth, 'setup': su.map, 'form': form, 'forms': forms}));
    if (!ok) throw ImiException('save_failed', saveFailedText);
    _auth = auth;
    _setup = su.map;
    _form = form;
    _forms = forms;
    _lastError = null;
    _online = true;
    _touch();
    await _keepStaff(staff);
    try {
      await _fetchProdDefs(token, su.map); // Production's lists, kept for offline use (a failure here never fails the sign-in)
    } catch (_) {}
    _emit();
    unawaited(syncNow());
    return session!;
  }

  /// The production definition version the set-up names for a species group (null when it names none).
  static int? _prodVersionIn(Json? setup, String group) {
    final f = setup?['forms'];
    if (group == 'red_meat' && f is Map && f['RM-PRODUCTION'] is Map && f['RM-PRODUCTION']['version_no'] is int) {
      return f['RM-PRODUCTION']['version_no'] as int;
    }
    final pd = setup?['production_definitions'];
    if (pd is Map && pd[group] is Map && pd[group]['version_no'] is int) return pd[group]['version_no'] as int;
    return null;
  }

  /// Fetches the production definition of every species group of the person's abattoirs and keeps it. [onlyMissing]: only a group
  /// with none kept yet, or whose kept version is not the one the set-up names.
  Future<void> _fetchProdDefs(String token, Json? setup, {bool onlyMissing = false}) async {
    final groups = <String>{
      for (final a in ((setup?['abattoirs'] as List?) ?? const []))
        if (a is Map) (a['species_group'] ?? 'red_meat').toString(),
    };
    final next = <String, dynamic>{..._prodDefs};
    var changed = false;
    for (final g in groups) {
      final have = next[g];
      final want = _prodVersionIn(setup, g);
      if (onlyMissing && have is Map && (want == null || have['version_no'] == want)) continue;
      final r = await api.productionDefinition(token, g);
      if (r.status != 200) continue;
      final m = r.map;
      final def = m['species'] is List ? m : (m['definition'] is Map ? (m['definition'] as Map).cast<String, dynamic>() : null);
      if (def == null) continue;
      next[g] = def;
      changed = true;
    }
    if (changed && await _commit(() => _Change(extra: {'prodDefs': next}))) {
      _prodDefs = next;
      _touch();
    }
  }

  @override
  Future<void> signOut() async {
    final t = _token;
    if (t != null) await api.logout(t); // revokes this pass and its device on the server; no signal = it simply runs out
    await localSignOut();
  }

  @override
  Future<void> localSignOut() async {
    _retry?.cancel();
    _auth = null;
    _staffList = null;
    _notes = [];
    _touch();
    try {
      await store.del('auth');
      await store.del('staffList');
      await store.del('notes');
    } catch (_) {/* memory is already cleared */}
    _emit();
  }

  Future<Json?> _fetchStaff() async {
    final t = _token;
    if (t == null) return null;
    return _keepStaff(await api.fsaPeople(t));
  }

  /// Keeps the answer of GET phone/fsa-people (as staff.mjs: a malformed answer is not kept).
  Future<Json?> _keepStaff(ApiResponse r) async {
    final c = r.status == 200 ? view.staffCacheFrom(r.body, _owner, now().millisecondsSinceEpoch) : null;
    if (c != null && await _commit(() => _Change(extra: {'staffList': c}))) {
      _staffList = c;
      _touch();
    }
    return c;
  }

  // ---------------- reference data ----------------
  @override
  Future<List<AbattoirRef>> abattoirs() async => [
        for (final a in ((_setup?['abattoirs'] as List?) ?? const []))
          if (a is Map)
            AbattoirRef(id: a['abattoir_id'].toString(), code: (a['code'] ?? '').toString(), name: (a['name'] ?? '').toString(),
                speciesGroup: (a['species_group'] ?? '').toString())
      ];

  Json? _abattoir(String id) =>
      ((_setup?['abattoirs'] as List?) ?? const []).whereType<Map>().where((a) => a['abattoir_id'].toString() == id).firstOrNull?.cast<String, dynamic>();

  /// Only the red meat Morning exists on the server today (RM-MORNING); another species has no form yet (null).
  @override
  Future<Map<String, dynamic>?> currentForm(String abattoirId) async {
    final ab = _abattoir(abattoirId);
    if (ab != null && ab['species_group'] != null && ab['species_group'] != 'red_meat') return null;
    return _form;
  }

  /// The FSA people of this person's abattoirs (id, name, role, abattoir_id), never himself. Empty when the list is missing, another
  /// person's, or older than 7 days (staff.mjs 'missing'/'stale': the Raise screen then takes a typed name).
  @override
  Future<List<Map<String, dynamic>>> fsaStaff() async {
    final c = _staffList;
    if (c == null || c['login'] != _owner) return const [];
    if (now().millisecondsSinceEpoch - ((c['kept_at'] as num?) ?? 0) > view.staffListStaleDays * 86400000) return const [];
    return [
      for (final e in ((c['abattoirs'] as Map?) ?? const {}).entries)
        for (final p in (e.value as List).whereType<Map>())
          if (p['person_id'] != c['person_id']) {...p.cast<String, dynamic>(), 'abattoir_id': e.key.toString()}
    ];
  }

  // ---------------- Production (build spec, 29 Nov 2026) ----------------
  /// The kept definition of the abattoir's species group (red meat when the set-up names none).
  @override
  Future<Map<String, dynamic>?> productionDefinition(String abattoirId) async {
    final g = (_abattoir(abattoirId)?['species_group'] ?? 'red_meat').toString();
    final d = _prodDefs[g];
    return d is Map ? d.cast<String, dynamic>() : null;
  }

  /// The set-up's tier, species group and lines of the abattoir (line_no added in the set-up's order when the server gives none).
  @override
  Future<Map<String, dynamic>?> productionSetup(String abattoirId) async {
    final ab = _abattoir(abattoirId);
    if (ab == null) return null;
    final lines = (ab['lines'] as List?) ?? const [];
    return {
      'tier': ab['tier'],
      'species_group': ab['species_group'],
      'lines': [
        for (var i = 0; i < lines.length; i++)
          if (lines[i] is Map) {...(lines[i] as Map).cast<String, dynamic>(), 'line_no': (lines[i] as Map)['line_no'] ?? i + 1},
      ],
    };
  }

  /// The abattoir's vet list: the set-up's `vets` of the abattoir when the server gives them (vets with and without a login), else the
  /// vets (with a login) on the FSA people list of that abattoir.
  @override
  Future<List<Map<String, dynamic>>> vets(String abattoirId) async {
    final listed = _abattoir(abattoirId)?['vets'];
    if (listed is List) {
      return [
        for (final v in listed)
          if (v is Map && (v['person_id'] ?? v['vet_id']) != null)
            {
              'person_id': (v['person_id'] ?? v['vet_id']).toString(),
              'display_name': (v['display_name'] ?? '').toString(),
              if (v['has_login'] is bool) 'has_login': v['has_login'],
            },
      ];
    }
    return [
      for (final p in await fsaStaff())
        if (p['abattoir_id']?.toString() == abattoirId && (p['role'] ?? '').toString().contains('veterinarian'))
          {'person_id': p['person_id'].toString(), 'display_name': (p['display_name'] ?? '').toString()},
    ];
  }

  @override
  Future<DayRecord> setProduction(String recordId, String itemKey, int slot, Map<String, dynamic>? data) async {
    final d0 = _requireDay(recordId);
    if (!itemKey.startsWith('prod.')) throw ImiException('unknown_item', reasonText['unknown_item']!);
    if (slot < 1) throw ImiException('bad_slot', reasonText['bad_slot']!);
    final shown = _record(d0).data;
    // The server refuses these; they are never queued (as the close guard): a closed day, and the instruction "may NOT commence".
    if (shown['closed'] != null) throw ImiException('record_closed', reasonText['record_closed']!);
    if (shown['prod_locked'] == true) throw ImiException('instruction_active', reasonText['instruction_active']!);
    final k = '$itemKey#$slot';
    final v = data == null ? null : (jsonDecode(jsonEncode(data)) as Map).cast<String, dynamic>();
    await _enqueue('entry.set', {'item_key': itemKey, 'slot': slot, 'data': v}, recordId, change: (m) {
      final d = {..._visible};
      final cur = d[recordId]!;
      final base = seen.baseFor(cur, k);
      final prod = <String, dynamic>{...((cur['prod'] as Map?) ?? const {})};
      if (v == null) {
        prod.remove(k);
      } else {
        prod[k] = v;
      }
      d[recordId] = _withoutRefusal({
        ...cur,
        'prod': prod,
        'prodAt': {...((cur['prodAt'] as Map?) ?? const {}), k: m['entered_at']},
        'prodMsg': {...((cur['prodMsg'] as Map?) ?? const {}), k: m['message_id']},
        'shown': seen.markSeen(cur, k, base),
      }, k);
      return d;
    });
    return day(recordId);
  }

  // ---------------- days ----------------
  Map? _formFor(Json day) => df.formForDay(_forms, day);

  @override
  Future<Map<String, dynamic>?> formFor(String recordId) async {
    final f = _formFor(_requireDay(recordId));
    return f == null ? null : {for (final e in f.entries) e.key.toString(): e.value};
  }

  String? _fingerprint(Json day) {
    final rid = day['rid']?.toString() ?? '';
    final version = _forms[day['form_version_id']];
    final hit = _fhCache[rid];
    if (hit != null && identical(hit.$1, day) && identical(hit.$2, version)) return hit.$3;
    final fh = _fingerprintNow(day);
    _fhCache[rid] = (day, version, fh);
    return fh;
  }

  String? _fingerprintNow(Json day) {
    final f = _formFor(day);
    if (f == null) return null;
    try {
      return morningFingerprint(f, day['chillers'], (day['values'] as Map?) ?? const {});
    } catch (_) {
      return null;
    }
  }

  /// The day as the screens get it: the stored day plus what view.mjs derives (decisions from the server's picture with this phone's
  /// own waiting ones on top). Added keys: decisions (derived), local_decisions, needs_resolution, prod_locked, decision_stale, holds,
  /// waiting, waiting_to_send (message ids still in the outbox), closed (also when the server says so), cars.
  DayRecord _record(Json day) {
    final fh = _fingerprint(day);
    final v = view.deriveMorning(day, fh);
    final server = day['server'] is Map ? day['server'] as Map : null;
    final closed = day['closed'] ?? (server?['closed'] == true ? {'at': server?['closed_at'], 'fromServer': true} : null);
    final data = <String, dynamic>{
      ...day,
      'local_decisions': day['decisions'],
      'decisions': v['decisions'],
      'latest_decision': v['latest'],
      'needs_resolution': v['needsRes'],
      'prod_locked': v['prodLocked'],
      'decision_stale': v['stale'],
      'holds': v['holds'],
      'waiting': v['waiting'],
      'facts_hash': fh,
      'closed': closed,
      'waiting_to_send': [for (final x in _ob.items) if (x['record_id'] == day['rid']) x['message_id']],
    };
    return DayRecord(recordId: day['rid'].toString(), abattoirId: day['abattoir_id'].toString(), date: day['date'].toString(), data: data);
  }

  @override
  Future<List<DayRecord>> days() async {
    final l = _visible.values.toList()..sort((a, b) => (b['opened_at'] ?? '').toString().compareTo((a['opened_at'] ?? '').toString()));
    return [for (final d in l) _record(d)];
  }

  @override
  Future<DayRecord> day(String recordId) async {
    final d = _visible[recordId];
    if (d == null) throw ImiException('not_found', 'This day is not on this phone.');
    return _record(d);
  }

  /// page.js enqueue: the message and its local change are built when the save's turn comes and saved together. Returns the message.
  Future<Json> _enqueue(String type, Json payload, String rid, {Map<String, Json>? Function(Json msg)? change, String? formVersionId}) async {
    final who = _owner;
    if (who == null) throw ImiException('auth', 'Sign in again (with signal). Nothing on this phone is lost.');
    final label = own.ownerLabel(_auth);
    final messageId = uuid4();
    final enteredAt = isoMs(now());
    Json? msg;
    final ok = await _commit(() {
      final d = _visible[rid];
      final base = type == 'entry.set' && d != null ? seen.baseFor(d, '${payload['item_key']}#${payload['slot']}') : null;
      final fv = d != null ? d['form_version_id'] : formVersionId;
      final o = _ob.copy();
      msg = o.add({
        'message_id': messageId, 'type': type, 'record_id': rid, 'form_version_id': ?fv, 'entered_at': enteredAt,
        'base_chain_seq': base, 'payload': payload,
      }, who, label);
      return _Change(outbox: o, days: change?.call(msg!));
    });
    if (!ok) throw ImiException('save_failed', saveFailedText);
    unawaited(Future(syncNow));
    return msg!;
  }

  Json _requireDay(String rid) {
    final d = _visible[rid];
    if (d == null) throw ImiException('not_found', 'This day is not on this phone.');
    return d;
  }

  @override
  Future<DayRecord> openDay(String abattoirId, String date) => openShift(abattoirId, date, 'Shift 1');

  @override
  Future<DayRecord> openShift(String abattoirId, String date, String shift) async {
    if (shift.trim().isEmpty) throw ImiException('malformed', 'Type the shift name.');
    if (shift.runes.length > shiftMax) {
      throw ImiException('malformed', 'Shift name: at most $shiftMax characters. Type it again, shorter.');
    }
    final ab = _abattoir(abattoirId);
    if (ab == null) throw ImiException('wrong_abattoir', 'This abattoir is not yours.');
    final form = _form;
    if (form == null) throw ImiException('no_form', 'The form is not on this phone yet. Sign in again with signal.');
    final rid = recordId(abattoirId, date, shift);
    if (_visible[rid] == null) {
      final day0 = <String, dynamic>{
        'rid': rid, 'abattoir_id': abattoirId, 'abattoir_code': ab['code'], 'abattoir_name': ab['name'], 'chillers': ab['chiller_count'],
        'date': date, 'shift': shift, 'form_version_id': form['form_version_id'], 'settings': df.settingsForNewDay(_setup, abattoirId, form),
        'values': <String, dynamic>{}, 'decisions': <dynamic>[], 'ncs': <dynamic>[], 'corrections': <dynamic>[],
        'opened_at': isoMs(now()), 'adopted': false, 'server': null,
      };
      await _enqueue('day.open', {'abattoir_id': abattoirId, 'record_date': date, 'shift': shift}, rid,
          change: (_) => {..._visible, rid: day0}, formVersionId: form['form_version_id']?.toString());
    }
    return _record(_visible[rid]!);
  }

  @override
  Future<List<Map<String, dynamic>>> openDays() async {
    final t = _token;
    if (t == null) return const [];
    final r = await api.openDays(t);
    if (r.status == 200 && r.map['open_days'] is List) {
      return [for (final x in r.map['open_days'] as List) if (x is Map) x.cast<String, dynamic>()];
    }
    return const [];
  }

  @override
  Future<DayRecord> joinDay(Map<String, dynamic> r) async {
    final rid = r['record_id'].toString();
    if (_visible[rid] == null) {
      final ab = _abattoir(r['abattoir_id'].toString());
      final ok = await _commit(() => _visible[rid] != null
          ? null
          : _Change(days: {
              ..._visible,
              rid: {
                'rid': rid, 'abattoir_id': r['abattoir_id'], 'abattoir_code': r['abattoir_code'], 'abattoir_name': r['abattoir_name'] ?? ab?['name'],
                'chillers': ab != null ? ab['chiller_count'] : 2, 'date': r['record_date'], 'shift': r['shift'],
                'form_version_id': r['form_version_id'], 'settings': r['settings_snapshot'], 'values': <String, dynamic>{},
                'decisions': <dynamic>[], 'ncs': <dynamic>[], 'corrections': <dynamic>[], 'opened_at': isoMs(now()), 'adopted': false, 'server': null,
              }
            }));
      if (!ok) throw ImiException('save_failed', saveFailedText);
    }
    await _refreshServer(rid);
    return day(rid);
  }

  /// value: a Map is sent as the answer object as-is ({answer}, {value}, {number, value}, {status, disease}, a lot); a bool is
  /// {answer: yes|no}; a String is {answer: s}; a num is {value: "n"}; null clears. itemId may carry the slot ("pre.ster#3"), else slot 1.
  static Json? answerObject(dynamic value) {
    if (value == null) return null;
    if (value is Map) return value.cast<String, dynamic>();
    if (value is bool) return {'answer': value ? 'yes' : 'no'};
    if (value is num) return {'value': value.toString()};
    return {'answer': value.toString()};
  }

  static Json _withoutRefusal(Json day, String k) {
    final re = day['refusedEntries'];
    if (re is! Map || !re.containsKey(k)) return day;
    return {...day, 'refusedEntries': Map<String, dynamic>.from(re)..remove(k)};
  }

  @override
  Future<DayRecord> setAnswer(String recordId, String itemId, dynamic value) async {
    _requireDay(recordId);
    final hash = itemId.lastIndexOf('#');
    final itemKey = hash > 0 ? itemId.substring(0, hash) : itemId;
    final slot = hash > 0 ? int.tryParse(itemId.substring(hash + 1)) ?? 1 : 1;
    final k = '$itemKey#$slot';
    final v = answerObject(value);
    final payload = v == null ? {'item_key': itemKey, 'slot': slot, 'clear': true} : {'item_key': itemKey, 'slot': slot, ...v};
    await _enqueue('entry.set', payload, recordId, change: (_) {
      final d = {..._visible};
      final cur = d[recordId]!;
      final base = seen.baseFor(cur, k);
      final values = <String, dynamic>{...((cur['values'] as Map?) ?? const {})};
      if (v == null) {
        values.remove(k);
      } else {
        values[k] = v;
      }
      d[recordId] = seen.forgetResync(_withoutRefusal({...cur, 'values': values, 'shown': seen.markSeen(cur, k, base)}, k), k);
      return d;
    });
    return day(recordId);
  }

  /// The fingerprint sent with a decision or a close: the rules module's, over the day's own form version with its numbers.
  String? _hashFor(Json d) => _fingerprint(d);

  @override
  Future<DayRecord> decide(String recordId, {required bool may, String? reasons}) async {
    final d0 = _requireDay(recordId);
    final fh = _hashFor(d0);
    if (may && fh == null) {
      throw ImiException('facts_hash_required', 'The form of this day is not on this phone yet: it is fetched when there is signal.');
    }
    final verdict = may ? 'may' : 'not';
    final latest = view.deriveMorning(d0, fh)['latest'] as Map?;
    final closed = _record(d0).data['closed'] != null;
    await _enqueue('decision.record', {'verdict': verdict, 'reasons': reasons ?? '', 'phone_facts_hash': fh}, recordId, change: (m) {
      final d = {..._visible};
      final cur = d[recordId]!;
      final at = isoMs(now());
      final rec = {'verdict': verdict, 'reasons': reasons ?? '', 'fh': fh, 'at': at, 'message_id': m['message_id'], 'resolution': null,
          'over': latest?['message_id']};
      d[recordId] = {...cur, 'decisions': [...((cur['decisions'] as List?) ?? const []), rec],
          if (closed && may) 'redecided': {'at': at, 'message_id': m['message_id']}};
      return d;
    });
    return day(recordId);
  }

  @override
  Future<DayRecord> closeDay(String recordId, {String? otherIssues}) async =>
      throw ImiException('signature_required', reasonText['signature_required']!);

  /// The server's morning.close checks (ledger/corrections.py), in its order, BEFORE anything is queued, so a close the server would
  /// refuse never enters the outbox: no decision, an incomplete Morning, a decision taken on other answers than the phone shows now.
  void _closeCheck(Json d0, String fh) {
    final latest = view.deriveMorning(d0, fh)['latest'] as Map?;
    if (latest == null) throw ImiException('no_decision', 'No Morning decision is recorded yet. Record the Morning decision first.');
    final f = _formFor(d0);
    if (f != null) {
      final ev = evaluate(f, d0['chillers'], (d0['values'] as Map?) ?? const {});
      if (!ev.complete) {
        final missing = [...ev.missing, ...ev.amMissing];
        throw ImiException('decision_incomplete',
            'The Morning cannot be closed: something is still missing${missing.isEmpty ? '' : ' (${missing.join(', ')})'}.');
      }
    }
    if (latest['fh'] != fh) {
      throw ImiException('decision_out_of_date', 'The inspection was changed after the decision. The decision must be recorded again.');
    }
  }

  /// otherIssues is kept on the phone only (closed.other_issues): morning.close carries only signature_png and facts_hash.
  @override
  Future<DayRecord> closeDaySigned(String recordId, {required String signaturePng, String? otherIssues}) async {
    final d0 = _requireDay(recordId);
    final fh = _hashFor(d0);
    if (fh == null) throw ImiException('facts_hash_required', 'The form of this day is not on this phone yet: it is fetched when there is signal.');
    _closeCheck(d0, fh);
    await _enqueue('morning.close', {'signature_png': signaturePng, 'facts_hash': fh}, recordId, change: (m) {
      final d = {..._visible};
      d[recordId] = {...d[recordId]!, 'closed': {'at': isoMs(now()), 'message_id': m['message_id'], 'other_issues': ?otherIssues}};
      return d;
    });
    return day(recordId);
  }

  /// car.mjs raisePayload: level, area, category, description (+ immediate_action, observed_on, due_on, clause, recipient,
  /// replaces_car_ref when filled), recipient_type (default abattoir), recipient_person_id only for fsa_staff. area/category come from
  /// [extra]; when missing they are 'Other' (the server requires both).
  @override
  Future<Map<String, dynamic>> raiseNonConformance(String recordId,
      {required String level, required String description, Map<String, dynamic> extra = const {}}) async {
    _requireDay(recordId);
    String s(String k) => (extra[k] ?? '').toString().trim();
    final p = <String, dynamic>{
      'level': level, 'area': s('area').isEmpty ? 'Other' : s('area'), 'category': s('category').isEmpty ? 'Other' : s('category'),
      'description': description.trim(),
    };
    if (s('immediate_action').isNotEmpty) p['immediate_action'] = s('immediate_action');
    for (final k in const ['observed_on', 'due_on', 'clause', 'recipient', 'replaces_car_ref']) {
      if (s(k).isNotEmpty) p[k] = s(k);
    }
    p['recipient_type'] = s('recipient_type').isEmpty ? 'abattoir' : s('recipient_type');
    if (p['recipient_type'] == 'fsa_staff' && s('recipient_person_id').isNotEmpty) p['recipient_person_id'] = s('recipient_person_id');
    return _enqueue('nc.raise', p, recordId, change: (m) {
      final d = {..._visible};
      final cur = d[recordId]!;
      d[recordId] = {...cur, 'ncs': [...((cur['ncs'] as List?) ?? const []), {...p, 'message_id': m['message_id'], 'at': isoMs(now()), 'released': null}]};
      return d;
    });
  }

  /// The server's CARs of this day (record state `cars`), then the CARs of EARLIER days still to follow up (`follow_up.cars`, marked
  /// follow_up: true). A CAR raised here but not yet received is not listed (the web phone lists only the server's).
  @override
  Future<List<Map<String, dynamic>>> cars(String recordId) async {
    final d = _requireDay(recordId);
    final server = d['server'] is Map ? d['server'] as Map : const {};
    final fu = server['follow_up'] is Map ? (server['follow_up'] as Map)['cars'] : null;
    return [
      for (final c in ((server['cars'] as List?) ?? const []).whereType<Map>()) c.cast<String, dynamic>(),
      for (final c in ((fu as List?) ?? const []).whereType<Map>()) {...c.cast<String, dynamic>(), 'follow_up': true},
    ];
  }

  @override
  Future<Map<String, dynamic>> send(String recordId, String type, Map<String, dynamic> payload) {
    final p = {for (final e in payload.entries) if (e.value != null) e.key: e.value}; // car.mjs: nothing undefined is sent
    return _enqueue(type, p, recordId, change: (m) {
      final cur = _visible[recordId];
      if (cur == null) return null; // a CAR of an earlier day not kept on this phone: only the message
      final at = isoMs(now());
      Json? next;
      switch (type) {
        case 'resolution.record':
          final latest = view.deriveMorning(cur, null)['latest'] as Map?;
          if (latest == null) break;
          final res = {'text': p['text'], 'at': at, 'message_id': m['message_id']};
          final decs = [for (final x in ((cur['decisions'] as List?) ?? const []).whereType<Map>()) x.cast<String, dynamic>()];
          final known = decs.any((x) => x['message_id'] == latest['message_id']);
          next = {...cur, 'decisions': known
              ? [for (final x in decs) x['message_id'] == latest['message_id'] ? {...x, 'resolution': res} : x]
              : [...decs, {'verdict': latest['verdict'], 'reasons': latest['reasons'], 'fh': latest['fh'], 'at': latest['at'],
                  'message_id': latest['message_id'], 'mirror': true, 'resolution': res}]};
        case 'line.release':
          final released = {'reason': p['reason'], 'at': at, 'message_id': m['message_id']};
          final ncs = [for (final x in ((cur['ncs'] as List?) ?? const []).whereType<Map>()) x.cast<String, dynamic>()];
          final known = ncs.any((n) => n['message_id'] == p['nc_message_id']);
          next = {...cur, 'ncs': known
              ? [for (final n in ncs) n['message_id'] == p['nc_message_id'] ? {...n, 'released': released} : n]
              : [...ncs, {'message_id': p['nc_message_id'], 'level': 'Critical', 'mirror': true, 'released': released}]};
        case 'morning.resign':
          next = {...cur, 'resigned': {'at': at, 'message_id': m['message_id']}};
        case 'correction.request':
          next = {...cur, 'corrections': [...((cur['corrections'] as List?) ?? const []), {...p, 'at': at, 'message_id': m['message_id']}]};
        case 'ca.record':
          next = {...cur, 'cas': {...((cur['cas'] as Map?) ?? const {}), '${p['item_key']}#${p['slot']}': {'message_id': m['message_id'],
              'action': p['action'], 'person_responsible': p['person_responsible'], 'at': at, 'signed': null}}};
        case 'disease.notify':
          next = {...cur, 'diseaseSteps': {...((cur['diseaseSteps'] as Map?) ?? const {}), '${p['step']}': {...p, 'local': true}}};
        case 'disease.report':
          next = {...cur, 'diseaseReports': [...((cur['diseaseReports'] as List?) ?? const []), {...p, 'local': true}]};
        case 'vet.marked':
          // The inspector's entry of the vet's decision on a detained carcass (R28), kept per detained carcass until the server's
          // picture (vet_detentions) shows it.
          final ref = (p['detention_entry_id'] ?? p['detention_message_id']).toString();
          next = {...cur, 'vetMarks': {...((cur['vetMarks'] as Map?) ?? const {}), ref: {...p, 'at': at, 'message_id': m['message_id']}}};
      }
      return next == null ? null : {..._visible, recordId: next};
    });
  }

  @override
  Future<List<Map<String, dynamic>>> notAccepted() async => [
        for (final n in shownNeeds(_ob))
          {
            ...n,
            'sentence': refusalSentence((n['message'] as Map?)?['type'] as String?, n['reason_code'] as String?, n['sentence'] as String?,
                itemKey: ((n['message'] as Map?)?['payload'] as Map?)?['item_key']?.toString()),
          }
      ];

  @override
  Future<void> clearNotAccepted() async {
    await _commit(() => _Change(outbox: clearRead(_ob)));
  }

  @override
  List<Map<String, dynamic>> get notifications => List.unmodifiable(_notes);

  // ---------------- the sync (page.js flush) ----------------
  @override
  Stream<SyncStatus> get syncStatus => _status.stream;
  SyncStatus? _lastStatus;
  @override
  SyncStatus? get lastSyncStatus => _lastStatus;

  Future<void>? _running;

  /// One sync at a time: a call while one runs waits for that one (and then runs again if work is left).
  @override
  Future<void> syncNow() async {
    final r = _running;
    if (r != null) {
      await r;
      if (pendingFor(_ob, _owner) == 0) return;
    }
    if (_running != null) return _running;
    final f = _syncOnce();
    _running = f;
    try {
      await f;
    } finally {
      if (identical(_running, f)) _running = null;
    }
  }

  /// After a sync with signal (at most every 5 minutes): fetch the person's name, roles and abattoirs again, so a change made on the
  /// server (a renamed abattoir, a new assignment) reaches a device that is already signed in. Failures are ignored (next time).
  DateTime? _profileAt;
  Future<void> _maybeRefreshProfile() async {
    final a0 = _auth;
    final token = a0?['token'];
    if (token is! String || !_online) return;
    final at = _profileAt;
    if (at != null && now().difference(at) < const Duration(minutes: 5)) return;
    _profileAt = now();
    try {
      final got = await Future.wait([api.me(token), api.setup(token)]);
      final me = got[0], su = got[1];
      if (me.status != 200 || su.status != 200 || !identical(_auth, a0)) return;
      final m = me.map;
      final person = ((a0!['person'] as Map?) ?? const {}).cast<String, dynamic>();
      if (m['person_id'] != null && m['person_id'].toString() != person['person_id']?.toString()) return; // never mix two people
      final a = <String, dynamic>{
        ...a0,
        'person': {...person, if (m['display_name'] != null) 'display_name': m['display_name']},
        if (m['roles'] is List) 'roles': m['roles'],
        if (m['assignments'] is List) 'assignments': m['assignments'],
      };
      final ok = await _commit(() => _Change(extra: {'auth': a, 'setup': su.map}));
      if (ok && identical(_auth, a0)) {
        _auth = a;
        _setup = su.map;
        _touch();
        _emit();
        // A species group with no production definition kept yet, or a newer version named by the set-up.
        unawaited(_fetchProdDefs(token, su.map, onlyMissing: true).catchError((_) {}));
      }
    } catch (_) {/* next sync tries again */}
  }

  Future<void> _syncOnce() async {
    if (_flushing) return;
    final a = _auth;
    final token = _token;
    if (a == null || token == null) return;
    _flushing = true;
    _retry?.cancel();
    final touched = <String>{};
    final stale = <String>{};
    var signIn = false;
    try {
      for (;;) {
        final batch = nextBatch(_ob, owner: _owner);
        if (batch.isEmpty) break;
        touched.addAll(batch.map((x) => x['record_id'].toString()));
        final res = await api.sync(token, {
          'device_id': a['device_id'], 'device_time': isoMs(now()), 'app_version': 'flutter-${ImiConfig.appVersion}',
          'messages': [for (final m in batch) wire(m)],
        });
        _online = res.status != 0;
        if (res.status != 0 && res.status != 200) _lastError = callRefusal(res).message;
        SyncOutcome? out;
        final saved = await _commit(() {
          final o = _ob.copy();
          out = applyResults(o, batch, res.status, res.body);
          final r0 = out!;
          for (final r in r0.refused) {
            if (r['reason_code'] == 'decision_out_of_date') stale.add(r['record_id'].toString());
          }
          for (final r in r0.results ?? const <Json>[]) {
            if (r['outcome'] == 'accepted' && ((r['warnings'] as List?) ?? const []).contains('phone_view_differs')) {
              final m = batch.where((x) => x['message_id'] == r['message_id']).firstOrNull;
              if (m != null) stale.add(m['record_id'].toString());
            }
          }
          // Refusals and accepted answers in the order they were sent, so a later message for the same answer wins. A refused answer is
          // rolled back to the server's last accepted one unless a newer answer for it is still waiting to be sent (fix 26 Nov 2026).
          final refusedById = {for (final r in r0.refused) r['message_id']: r};
          final resultById = {for (final r in r0.results ?? const <Json>[]) r['message_id']: r};
          String keyOf(Map p) => '${p['item_key']}#${p['slot']}';
          final d = {..._visible};
          var changed = false;
          for (final sent in batch) {
            final rid = sent['record_id'].toString();
            final cur = d[rid];
            if (cur == null) continue;
            final ref = refusedById[sent['message_id']];
            final r = resultById[sent['message_id']];
            if (ref != null) {
              final waiting = {for (final x in o.items) if (x['record_id'] == rid && x['type'] == 'entry.set' && x['payload'] is Map) keyOf(x['payload'] as Map)};
              final u = undoRefused(cur, [ref], keepValues: waiting);
              if (u != null && !identical(u, cur)) {
                d[rid] = u;
                changed = true;
              }
            } else if (r != null && sent['type'] == 'entry.set' && r['outcome'] == 'accepted' && r['chain_seq'] is int && sent['payload'] is Map) {
              final p = sent['payload'] as Map;
              final ak = keyOf(p);
              d[rid] = _withoutRefusal(seen.noteAccepted(cur, ak, r['chain_seq'] as int, payload: p), ak);
              changed = true;
            }
          }
          final nd = changed ? d : null;
          return _Change(outbox: o, days: nd);
        });
        if (!saved) break;
        if (res.status == 200) {
          _lastSync = now();
          _lastError = null;
          unawaited(_maybeRefreshProfile()); // every successful sync path (timer, signal back, tap) refreshes name/roles/abattoirs
        }
        if (out!.signIn) {
          signIn = true;
          break;
        }
        if (out!.retry) {
          _retry = Timer(retryDelay(_ob.attempts), () => syncNow());
          break;
        }
      }
    } finally {
      _flushing = false;
    }
    if (signIn) {
      // 401/403 with a pass: the pass is dropped and the person signs in again; the outbox and the days stay (coordinator, 26 Nov 2026).
      await localSignOut();
      _lastError = 'Sign in again (with signal). Nothing on this phone is lost.';
      _emit();
      return;
    }
    if (!_online) {
      _emit();
      return;
    }
    final today = saDate(now());
    for (final d in _visible.values) {
      if (d['date'] == today) touched.add(d['rid'].toString());
    }
    for (final rid in touched) {
      await _refreshServer(rid);
    }
    for (final rid in stale) {
      await _commit(() {
        final cur = _visible[rid];
        if (cur == null || cur['server'] is! Map) return null;
        final pending = _ob.items.where((x) => x['record_id'] == rid && x['type'] == 'entry.set').toList();
        return _Change(days: {..._visible, rid: seen.adoptSnapshot(cur, cur['server'] as Map, pending)});
      });
    }
    final t = _token;
    if (t == null) return;
    final nr = await api.notifications(t);
    if (nr.status == 200 && nr.map['notifications'] is List) {
      _notes = [for (final x in nr.map['notifications'] as List) if (x is Map) x.cast<String, dynamic>()];
      _touch();
      await _commit(() => _Change(extra: {'notes': _notes}));
    }
    if (view.staffNeedsRefresh(_staffList, _owner, now().millisecondsSinceEpoch)) await _fetchStaff();
    _emit();
  }

  /// page.js refreshServer: the server's picture of the day, merged (seen.mjs); a form version not on this phone is fetched.
  Future<void> _refreshServer(String rid) async {
    final a = _auth;
    final t = _token;
    if (a == null || t == null || _visible[rid] == null) return;
    final r = await api.recordState(t, rid);
    if (!identical(_auth, a) || r.status != 200) return; // another person signed in meanwhile: not theirs to see
    // The Morning's merge sees only the Morning's answers; Production entries (if the picture holds any) are merged into day.prod.
    final full = r.map;
    final snap = seen.withoutProdValues(full);
    final prodSnap = seen.prodValuesOf(full);
    final noneSlots = seen.prodNoneSlotsOf(full); // another phone's "No ... condemned today" (the summary's none_slot)
    await _commit(() {
      final cur = _visible[rid];
      if (cur == null) return null;
      String keyOf(Map x) => '${(x['payload'] as Map)['item_key']}#${(x['payload'] as Map)['slot']}';
      final pendingKeys = {for (final x in _ob.items) if (x['record_id'] == rid && x['type'] == 'entry.set' && x['payload'] is Map) keyOf(x)};
      final heldKeys = {
        for (final h in _ob.held)
          if (h['message'] is Map && (h['message'] as Map)['record_id'] == rid && (h['message'] as Map)['type'] == 'entry.set' && (h['message'] as Map)['payload'] is Map)
            keyOf(h['message'] as Map)
      };
      var local = seen.mergeSnapshot(cur, snap, pendingKeys, heldKeys);
      if (prodSnap != null) {
        local = seen.mergeProd(local, prodSnap, {...pendingKeys, ...heldKeys}, complete: seen.prodValuesComplete(full));
      }
      if (noneSlots != null) local = seen.mergeNoneSlots(local, noneSlots, {...pendingKeys, ...heldKeys});
      local['server'] = snap;
      return _Change(days: {..._visible, rid: local});
    });
    final d = _visible[rid];
    final no = (d?['server'] as Map?)?['form_version_no'];
    if (d != null && _formFor(d) == null && no is int) {
      final f = await api.formVersion(t, no);
      if (f.status == 200 && f.map['form_version_id'] == d['form_version_id']) {
        final next = {..._forms, f.map['form_version_id'].toString(): f.map};
        if (await _commit(() => _Change(extra: {'forms': next}))) {
          _forms = next;
          _touch();
        }
      }
    }
  }
}
