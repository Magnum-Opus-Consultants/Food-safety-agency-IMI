// Invented data in memory, so the screens run with no server (--dart-define=FAKE=1). Same shapes as the real services: a day's `data`
// is the web phone's day object (values keyed "item_key#slot", decisions, ncs, closed ...). Nothing here is real.
import 'dart:async';
import 'dart:convert';

import '../rules/morning_rules.dart' show formForDay, morningFingerprint;
import '../sync/view.dart' show deriveMorning;
import 'fake_form.dart';
import 'fake_production.dart';
import 'services.dart';

class FakeServices implements ImiServices {
  /// Simulated time a call "takes" (zero in tests).
  final Duration delay;
  FakeServices({this.delay = const Duration(milliseconds: 150)});

  Session? _session;
  final Map<String, DayRecord> _days = {};
  final List<Map<String, dynamic>> _outbox = [];
  final List<Map<String, dynamic>> _needs = [];
  final List<Map<String, dynamic>> _notes = [];
  final _status = StreamController<SyncStatus>.broadcast();
  DateTime? _lastSync;
  int _n = 0;

  static const formVersionId = '620b3d2b-0000-4000-8000-00000000f002';
  static const abattoirList = [
    AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000a', code: 'PR-ALPHA', name: 'Alpha Abattoir (invented)', speciesGroup: 'red_meat'),
    AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000b', code: 'PR-BRAVO', name: 'Bravo Abattoir (invented)', speciesGroup: 'red_meat'),
    AbattoirRef(id: 'aaaaaaaa-0000-4000-8000-00000000000c', code: 'PR-CHARLIE', name: 'Charlie Abattoir (invented)', speciesGroup: 'red_meat'),
  ];

  /// The v2 Morning form as the API returns it (backend/formdefs/data/RM-MORNING-v2.json plus the API's own fields).
  /// The form versions on this "phone", keyed by form_version_id (a test may add an older version a day was opened on).
  final Map<String, Map<String, dynamic>> forms = {formVersionId: form()};

  /// What currentForm answers (a test may put a newer version here; a day is still judged by its own version).
  Map<String, dynamic>? currentFormOverride;

  /// Every message queued on this "phone" (kept after a sync; tests count what was sent).
  final List<Map<String, dynamic>> sent = [];

  /// Test hook: the next sync refuses a waiting morning.close with this reason code (the close is undone, as the real services do).
  String? refuseCloseOnSync;

  /// The production definition this "phone" holds (the design's red meat lists); null with [noProductionDefinition].
  final Map<String, dynamic> productionDef = rmProductionV1();
  bool noProductionDefinition = false;

  /// The production set-up of the invented abattoirs (tier and lines), as /api/v1/setup gives it. A test may change it.
  /// Alpha: low tier, the design's three lines; Bravo: medium tier, two lines; Charlie: high tier, one mixed line.
  final Map<String, Map<String, dynamic>> productionSetups = {
    abattoirList[0].id: {
      'tier': 'low', 'species_group': 'red_meat',
      'lines': [
        {'line_no': 1, 'name': 'Cattle line', 'species': ['Cattle', 'Calves', 'Horses']},
        {'line_no': 2, 'name': 'Sheep and goat line', 'species': ['Sheep', 'Goats']},
        {'line_no': 3, 'name': 'Pig line', 'species': ['Pigs (porkers)']},
      ],
    },
    abattoirList[1].id: {
      'tier': 'medium', 'species_group': 'red_meat',
      'lines': [
        {'line_no': 1, 'name': 'Cattle line', 'species': ['Cattle', 'Calves']},
        {'line_no': 2, 'name': 'Sheep and goat line', 'species': ['Sheep', 'Goats']},
      ],
    },
    abattoirList[2].id: {
      'tier': 'high', 'species_group': 'red_meat',
      'lines': [
        {'line_no': 1, 'name': 'Line 1', 'species': ['Cattle', 'Sheep']},
      ],
    },
  };

  /// The vets of the invented abattoirs (the vet list of ledger/vet.py: with or without a login).
  final Map<String, List<Map<String, dynamic>>> vetLists = {
    abattoirList[0].id: [
      {'person_id': 'p-1', 'display_name': 'Sam Vet (invented)', 'has_login': true},
      {'person_id': 'p-4', 'display_name': 'Lerato Vet (invented)', 'has_login': false},
    ],
    abattoirList[1].id: [
      {'person_id': 'p-5', 'display_name': 'Johan Vet (invented)', 'has_login': true},
    ],
    abattoirList[2].id: const [],
  };

  static Map<String, dynamic> form() {
    final f = (jsonDecode(rmMorningV2Json) as Map).cast<String, dynamic>();
    f.remove('_note');
    return {...f, 'form_version_id': formVersionId, 'state': 'published', 'signed_off_by': null, 'signed_off_on': null};
  }

  Future<void> _wait() => delay == Duration.zero ? Future.value() : Future.delayed(delay);
  String _id() => 'fake-${DateTime.now().microsecondsSinceEpoch}-${_n++}';
  int _rev = 0;

  /// Bumped with every change of the invented data (and with every status sent, as anything may have changed then).
  @override
  int? get dataRevision => _rev;

  void _emit({String? error}) {
    _rev++;
    _lastStatus = SyncStatus(pending: _outbox.length, refused: _needs.length, lastSync: _lastSync, online: true, lastError: error);
    _status.add(_lastStatus!);
  }

  @override
  Future<void> init() async => _emit();

  @override
  Session? get session => _session;

  @override
  Future<Session> signIn(String login, String password) async {
    await _wait();
    if (login.trim().isEmpty || password.isEmpty) {
      throw ImiException('auth', 'Sign-in refused: the login name or the password is not right, or the account is switched off.');
    }
    _session = Session(
      personId: '3f77231a-0000-4000-8000-000000000001',
      loginHint: login.trim(),
      displayName: '${login.trim()} (practice)',
      roles: const ['inspector'],
      assignments: [for (final a in abattoirList) {'role': 'inspector', 'scope_type': 'abattoir', 'scope_value': a.code}],
    );
    return _session!;
  }

  @override
  Future<void> signOut() async => _session = null;

  @override
  Future<void> localSignOut() async => _session = null;

  @override
  Future<List<AbattoirRef>> abattoirs() async => abattoirList;

  @override
  Future<Map<String, dynamic>?> currentForm(String abattoirId) async => currentFormOverride ?? form();

  @override
  Future<Map<String, dynamic>?> formFor(String recordId) async {
    final f = formForDay(forms, (await day(recordId)).data);
    return f == null ? null : {for (final e in f.entries) e.key.toString(): e.value};
  }

  String? _fingerprint(Map<String, dynamic> data) {
    final f = formForDay(forms, data);
    return f == null ? null : morningFingerprint(f, data['chillers'], (data['values'] as Map?) ?? const {});
  }

  @override
  Future<List<Map<String, dynamic>>> fsaStaff() async => [
        {'person_id': 'p-1', 'display_name': 'Sam Vet (invented)', 'role': 'veterinarian', 'abattoir_id': abattoirList[0].id},
        {'person_id': 'p-2', 'display_name': 'Thandi Inspector (invented)', 'role': 'inspector', 'abattoir_id': abattoirList[1].id},
        {'person_id': 'p-3', 'display_name': 'Pieter Inspector (invented)', 'role': 'inspector', 'abattoir_id': abattoirList[2].id},
      ];

  @override
  Future<List<DayRecord>> days() async {
    final l = _days.values.toList()..sort((a, b) => (b.data['opened_at'] as String).compareTo(a.data['opened_at'] as String));
    return l;
  }

  @override
  Future<DayRecord> openDay(String abattoirId, String date) => openShift(abattoirId, date, 'Shift 1');

  @override
  Future<DayRecord> openShift(String abattoirId, String date, String shift) async {
    final ab = abattoirList.where((a) => a.id == abattoirId).firstOrNull;
    if (ab == null) throw ImiException('wrong_abattoir', 'This abattoir is not yours.');
    final rid = 'fake-$abattoirId-$date-$shift';
    final have = _days[rid];
    if (have != null) return have;
    final d = DayRecord(recordId: rid, abattoirId: abattoirId, date: date, data: {
      'rid': rid, 'abattoir_id': abattoirId, 'abattoir_code': ab.code, 'abattoir_name': ab.name, 'chillers': 2, 'date': date,
      'shift': shift, 'form_version_id': formVersionId, 'settings': {'pre.ster': 5, 'pre.hw': 5}, 'values': <String, dynamic>{},
      'decisions': <dynamic>[], 'ncs': <dynamic>[], 'corrections': <dynamic>[], 'opened_at': DateTime.now().toUtc().toIso8601String(),
      'adopted': false, 'server': null,
    });
    _days[rid] = d;
    _queue('day.open', rid, {'abattoir_id': abattoirId, 'record_date': date, 'shift': shift});
    return d;
  }

  @override
  Future<List<Map<String, dynamic>>> openDays() async => const [];

  @override
  Future<DayRecord> joinDay(Map<String, dynamic> openDay) async =>
      openShift(openDay['abattoir_id'].toString(), openDay['record_date'].toString(), (openDay['shift'] ?? 'Shift 1').toString());

  @override
  Future<DayRecord> day(String recordId) async {
    final d = _days[recordId];
    if (d == null) throw ImiException('not_found', 'This day is not on this phone.');
    // As the real services: the message ids of this day still in the outbox (not yet accepted by the server).
    return DayRecord(recordId: d.recordId, abattoirId: d.abattoirId, date: d.date, data: {
      ...d.data,
      'waiting_to_send': [for (final m in _outbox) if (m['record_id'] == recordId) m['message_id']],
    });
  }

  DayRecord _put(String rid, Map<String, dynamic> data) {
    final old = _days[rid]!;
    final kept = {...data}..remove('waiting_to_send');
    _rev++;
    return _days[rid] = DayRecord(recordId: rid, abattoirId: old.abattoirId, date: old.date, data: kept);
  }

  Map<String, dynamic> _queue(String type, String rid, Map<String, dynamic> payload) {
    final m = {'message_id': _id(), 'type': type, 'record_id': rid, 'entered_at': DateTime.now().toUtc().toIso8601String(), 'payload': payload};
    _outbox.add(m);
    sent.add(m);
    _emit();
    return m;
  }

  @override
  Future<DayRecord> setAnswer(String recordId, String itemId, dynamic value) async {
    final d = await day(recordId);
    final k = itemId.contains('#') ? itemId : '$itemId#1';
    final i = k.lastIndexOf('#');
    final v = answerObject(value);
    final values = Map<String, dynamic>.from(d.data['values'] as Map);
    if (v == null) {
      values.remove(k);
    } else {
      values[k] = v;
    }
    final slot = int.parse(k.substring(i + 1));
    _queue('entry.set', recordId,
        v == null ? {'item_key': k.substring(0, i), 'slot': slot, 'clear': true} : {'item_key': k.substring(0, i), 'slot': slot, ...v});
    return _put(recordId, {...d.data, 'values': values});
  }

  /// The same conversion as ImiServicesImpl: a Map is kept as-is; bool -> {answer: yes|no}; String -> {answer}; num -> {value: "n"}.
  static Map<String, dynamic>? answerObject(dynamic value) {
    if (value == null) return null;
    if (value is Map) return value.cast<String, dynamic>();
    if (value is bool) return {'answer': value ? 'yes' : 'no'};
    if (value is num) return {'value': value.toString()};
    return {'answer': value.toString()};
  }

  @override
  Future<DayRecord> decide(String recordId, {required bool may, String? reasons}) async {
    final d = await day(recordId);
    if (!may && (reasons ?? '').trim().isEmpty) throw ImiException('reasons_required', 'Reasons are required.');
    final fh = _fingerprint(d.data);
    final m = _queue('decision.record', recordId, {'verdict': may ? 'may' : 'not', 'reasons': reasons ?? '', 'phone_facts_hash': fh});
    final rec = {'verdict': may ? 'may' : 'not', 'reasons': reasons ?? '', 'fh': fh, 'at': m['entered_at'], 'message_id': m['message_id'], 'resolution': null};
    return _put(recordId, {...d.data, 'decisions': [...(d.data['decisions'] as List), rec]});
  }

  @override
  Future<DayRecord> closeDay(String recordId, {String? otherIssues}) =>
      closeDaySigned(recordId, signaturePng: 'data:image/png;base64,fake', otherIssues: otherIssues);

  @override
  Future<DayRecord> closeDaySigned(String recordId, {required String signaturePng, String? otherIssues}) async {
    final d = await day(recordId);
    final m = _queue('morning.close', recordId, {'signature_png': signaturePng, 'facts_hash': _fingerprint(d.data)});
    _put(recordId, {...d.data, 'closed': {'at': m['entered_at'], 'message_id': m['message_id'], 'other_issues': otherIssues}});
    return day(recordId);
  }

  @override
  Future<Map<String, dynamic>> raiseNonConformance(String recordId,
      {required String level, required String description, Map<String, dynamic> extra = const {}}) async {
    final d = await day(recordId);
    final payload = {'level': level, 'area': 'Other', 'category': 'Other', 'recipient_type': 'abattoir', ...extra, 'description': description};
    final m = _queue('nc.raise', recordId, payload);
    final nc = {...payload, 'message_id': m['message_id'], 'at': m['entered_at'], 'released': null};
    _put(recordId, {...d.data, 'ncs': [...(d.data['ncs'] as List), nc]});
    return m;
  }

  @override
  Future<List<Map<String, dynamic>>> cars(String recordId) async {
    final d = await day(recordId);
    var i = 0;
    return [
      for (final nc in (d.data['ncs'] as List).cast<Map>())
        {
          'nc_message_id': nc['message_id'],
          'car_number': '261126-PRCHAR-${nc['level'].toString().substring(0, 2).toUpperCase()}-${(++i).toString().padLeft(3, '0')}',
          'level': nc['level'], 'area': nc['area'], 'description': nc['description'], 'status': 'raised',
          'status_text': 'Raised, not issued yet', 'record_id': recordId,
        }
    ];
  }

  @override
  Future<Map<String, dynamic>> send(String recordId, String type, Map<String, dynamic> payload) async {
    final m = _queue(type, recordId, payload);
    final d = _days[recordId];
    if (type == 'resolution.record' && d != null) {
      // As the real services: the resolution goes on the latest decision, so the day no longer needs one.
      final decs = [for (final x in ((d.data['decisions'] as List?) ?? const []).whereType<Map>()) x.cast<String, dynamic>()];
      if (decs.isNotEmpty) {
        decs[decs.length - 1] = {...decs.last, 'resolution': {'text': payload['text'], 'at': m['entered_at'], 'message_id': m['message_id']}};
        _put(recordId, {...d.data, 'decisions': decs});
      }
    }
    if (type == 'vet.marked' && d != null) {
      final ref = (payload['detention_entry_id'] ?? payload['detention_message_id']).toString();
      _put(recordId, {
        ...d.data,
        'vetMarks': {...((d.data['vetMarks'] as Map?) ?? const {}), ref: {...payload, 'at': m['entered_at'], 'message_id': m['message_id']}},
      });
    }
    return m;
  }

  // ---- Production
  @override
  Future<Map<String, dynamic>?> productionDefinition(String abattoirId) async => noProductionDefinition ? null : productionDef;

  @override
  Future<Map<String, dynamic>?> productionSetup(String abattoirId) async => productionSetups[abattoirId];

  @override
  Future<List<Map<String, dynamic>>> vets(String abattoirId) async => vetLists[abattoirId] ?? const [];

  @override
  Future<DayRecord> setProduction(String recordId, String itemKey, int slot, Map<String, dynamic>? data) async {
    final d = await day(recordId);
    if (!itemKey.startsWith('prod.')) throw ImiException('unknown_item', 'This question is not on the form of this day.');
    if (d.data['closed'] != null) throw ImiException('record_closed', 'This day is closed. Ask the regional manager for a correction.');
    if (deriveMorning(d.data, _fingerprint(d.data))['prodLocked'] == true) {
      throw ImiException('instruction_active', 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.');
    }
    final k = '$itemKey#$slot';
    final v = data == null ? null : (jsonDecode(jsonEncode(data)) as Map).cast<String, dynamic>();
    final m = _queue('entry.set', recordId, {'item_key': itemKey, 'slot': slot, 'data': v});
    final prod = Map<String, dynamic>.from((d.data['prod'] as Map?) ?? const {});
    if (v == null) {
      prod.remove(k);
    } else {
      prod[k] = v;
    }
    return _put(recordId, {
      ...d.data,
      'prod': prod,
      'prodAt': {...((d.data['prodAt'] as Map?) ?? const {}), k: m['entered_at']},
      'prodMsg': {...((d.data['prodMsg'] as Map?) ?? const {}), k: m['message_id']},
    });
  }

  @override
  Future<List<Map<String, dynamic>>> notAccepted() async => List.of(_needs);

  @override
  Future<void> clearNotAccepted() async {
    _needs.clear();
    _emit();
  }

  @override
  List<Map<String, dynamic>> get notifications => List.unmodifiable(_notes);

  @override
  Stream<SyncStatus> get syncStatus => _status.stream;
  SyncStatus? _lastStatus;
  @override
  SyncStatus? get lastSyncStatus => _lastStatus;

  @override
  Future<void> syncNow() async {
    await _wait();
    final code = refuseCloseOnSync;
    if (code != null) {
      for (final m in _outbox.where((m) => m['type'] == 'morning.close').toList()) {
        final rid = m['record_id'] as String;
        final d = _days[rid];
        if (d != null) _put(rid, {...d.data, 'closed': null});
        _needs.add({'message': m, 'reason_code': code, 'sentence': 'Closing the Morning was not accepted ($code).'});
      }
      refuseCloseOnSync = null;
    }
    _outbox.clear();
    _lastSync = DateTime.now();
    _emit();
  }
}
