// The open day: its record, its OWN form, the rule findings. One per Day screen, shared with the part screens.
//
// Speed, with the same results: the rules run once per change of the answers / form / pinned numbers (memoised here), not once per
// build or per widget; a sync event that changed nothing the services hold (ImiServices.dataRevision) is not read again; events that
// come while a read runs are folded into ONE more read.
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/services.dart';
import '../rules/morning_rules.dart' show MorningRulesImpl, daySettings, morningFingerprint;
import '../rules/production_rules.dart';
import 'model.dart';
import 'production_ui.dart';
import 'screens/guard.dart';

class DayController extends ChangeNotifier {
  final ImiServices imi;
  final MorningRules rules;
  final String recordId;
  DayController({required this.imi, required this.rules, required this.recordId});

  DayRecord? _rec;
  DayView? _view;

  /// The day as the services last gave it.
  DayRecord? get rec => _rec;
  set rec(DayRecord? r) {
    if (!identical(r, _rec)) _view = null;
    _rec = r;
  }

  FormDef? form;

  /// The day's own form exactly as the services gave it (formFor): the one the fingerprint is made over.
  Map<String, dynamic>? formRaw;

  /// The "Not accepted" lines of this day (from notAccepted), refreshed with every reload.
  List<Map<String, dynamic>> refusals = const [];
  StreamSubscription<SyncStatus>? _syncSub;
  bool _disposed = false;

  /// What the inspector picked on the Morning screen (section, verdict, typed reasons/resolution). Kept here, beside the record and
  /// never touched by a reload, so a background sync (or a rebuild of the screen) does not jump back to the first section.
  String? morningSection;
  bool? pickedVerdict;
  final reasonsText = TextEditingController();
  final resolutionText = TextEditingController();

  /// Answers being saved now ("item_key#slot" -> value), so a second tap during the save does not send it again.
  final Map<String, dynamic> _saving = {};
  Object? loadError;
  Findings findings = Findings(const []);
  Map<String, dynamic> decision = const {};
  List<Map<String, dynamic>> cars = const [];

  /// Reading rows added with "Add a reading" and not yet typed in, per item (shown on this phone only: an empty row is not an answer,
  /// so it is not sent and does not put the decision out of date; it is saved when something is typed in it).
  final Map<String, int> shownRows = {};

  void showAnotherRow(String itemKey, int upTo) {
    shownRows[itemKey] = upTo;
    notifyListeners();
  }
  bool busy = false;

  // ---------------- Production (build spec, 29 Nov 2026) ----------------
  /// The production definition (the abattoir's species group), kept on the device; null = not on this device yet.
  ProductionDef? prodDef;
  Map<String, dynamic>? _prodDefRaw;

  /// The abattoir's tier and lines (set-up).
  ProdSetup prodSetup = ProdSetup.empty;
  Map<String, dynamic>? _prodSetupRaw;

  /// The abattoir's vets (for the detained carcass's decision).
  List<Map<String, dynamic>> vetList = const [];

  /// What is picked and typed on the Production screen and not saved yet.
  final prodUi = ProductionUi();

  /// The clock the due checks are judged by (a test may replace it).
  DateTime Function() clock = DateTime.now;

  ProdEntries? _prodEntries;
  Object? _prodOf;

  /// The day's production entries ({"item_key#slot": data}), worked out once per record.
  ProdEntries get prod {
    final raw = rec?.data['prod'];
    if (_prodEntries != null && identical(_prodOf, raw)) return _prodEntries!;
    _prodOf = raw;
    return _prodEntries = ProdEntries.of(raw is Map ? raw : null);
  }

  /// Production capture is read-only: the day is closed, or "may NOT commence" stands (the instruction, R13).
  bool get prodReadOnly => rec == null || closed || view.prodLocked;

  /// Something on the Production screen changed that is only kept here (a pick, a draft): show it.
  void prodChanged() {
    if (!_disposed) notifyListeners();
  }

  /// The open items before "Production complete" (the design's issues()).
  List<String> get prodIssues {
    final d = prodDef;
    if (d == null) return const [];
    return productionIssues(def: d, setup: prodSetup, entries: prod, openDrafts: prodUi.openDrafts, now: clock());
  }

  /// The "Not accepted" lines of this day's Production entries and vet decisions.
  List<Map<String, dynamic>> get prodRefusals => [
        for (final n in refusals)
          if (((n['message'] as Map?)?['type'] == 'vet.marked') ||
              isProductionKey((((n['message'] as Map?)?['payload'] as Map?)?['item_key'])?.toString()))
            n
      ];

  Future<void> _fetchProduction(DayRecord r) async {
    try {
      final raw = await imi.productionDefinition(r.abattoirId);
      if (!identical(raw, _prodDefRaw)) {
        _prodDefRaw = raw;
        prodDef = ProductionDef.parse(raw);
      }
    } catch (_) {}
    try {
      final s = await imi.productionSetup(r.abattoirId);
      if (!identical(s, _prodSetupRaw)) {
        _prodSetupRaw = s;
        prodSetup = ProdSetup.parse(s);
      }
    } catch (_) {}
    try {
      vetList = await imi.vets(r.abattoirId);
    } catch (_) {}
  }

  /// Saves one Production entry (entry.set {item_key, slot, data}; data null removes the row). Saved on the device first.
  Future<bool> setProd(BuildContext context, String itemKey, int slot, Map<String, dynamic>? data, {String? done}) async {
    if (rec == null) return false;
    final r = await guarded(context, () => imi.setProduction(recordId, itemKey, slot, data), done: done);
    if (r != null) _set(r);
    return r != null;
  }

  /// The vet's decision on a detained carcass, entered by the inspector for the vet (vet.marked, R28). Never under the lock or the close
  /// (R30): the vet's lines always flow in.
  Future<bool> recordVet(BuildContext context, Map<String, dynamic> payload) async {
    final m = await guarded(context, () => imi.send(recordId, 'vet.marked', payload),
        done: "The vet's decision is saved on this device. It is sent to FSA when there is signal.");
    if (m == null) return false;
    try {
      _set(await imi.day(recordId));
    } catch (_) {}
    return true;
  }

  DayView get view => _view ??= DayView(rec!);
  bool get ready => rec != null;
  bool get closed => rec != null && view.closed;

  /// The day is judged by its OWN form version with its pinned numbers (ImiServices.formFor), never the abattoir's current form.
  /// While the screen is open, every sync status (a sync finished, a merge, a refusal) reloads the day.
  Future<void> load() async {
    _syncSub ??= imi.syncStatus.listen((_) => _onSync());
    try {
      await _fetch();
    } catch (e) {
      loadError = e;
    }
    if (!_disposed) notifyListeners();
    // Fetch the server's picture of the day (its CARs, other phones' answers); the reload follows the sync status.
    if (loadError == null) unawaited(imi.syncNow().catchError((_) {}));
  }

  /// The services' dataRevision at the start of the last read that succeeded (null = not known).
  int? _readRev;
  bool _reloading = false;
  bool _reloadAgain = false;

  /// A sync status: read again unless the services say nothing changed since the last read; one read at a time.
  void _onSync() {
    if (_disposed) return;
    final r = imi.dataRevision;
    if (r != null && r == _readRev && !_reloading) return;
    unawaited(reload());
  }

  /// Reads the day again from the services (after a background sync). Errors keep what is shown. A call while a read runs asks for
  /// one more read after it (calls are folded, never lost).
  Future<void> reload() async {
    if (_disposed) return;
    if (_reloading) {
      _reloadAgain = true;
      return;
    }
    _reloading = true;
    try {
      do {
        _reloadAgain = false;
        try {
          await _fetch();
          loadError = null;
        } catch (_) {
          continue;
        }
        if (!_disposed) notifyListeners();
      } while (_reloadAgain && !_disposed);
    } finally {
      _reloading = false;
    }
  }

  Future<void> _fetch() async {
    final rev = imi.dataRevision;
    final r = await imi.day(recordId);
    final raw = await imi.formFor(recordId);
    await _fetchProduction(r);
    rec = r;
    _setForm(raw);
    _evaluate();
    await refreshCars();
    await _refreshRefusals();
    _readRev = rev;
  }

  /// Keeps the form objects when the services give the same form again (the same items list, equal other fields), so what is worked
  /// out from the form (rules results, sections, the item widgets) is kept too.
  void _setForm(Map<String, dynamic>? raw) {
    final old = formRaw;
    if (old != null && raw != null && identical(old['items'], raw['items']) && old.length == raw.length) {
      var same = true;
      for (final e in raw.entries) {
        if (e.key == 'items') continue;
        if (!old.containsKey(e.key) || !deepSame(old[e.key], e.value)) {
          same = false;
          break;
        }
      }
      if (same) return;
    }
    formRaw = raw;
    form = FormDef.parse(raw);
  }

  Future<void> _refreshRefusals() async {
    try {
      refusals = [
        for (final n in await imi.notAccepted())
          if ((n['message'] as Map?)?['record_id']?.toString() == recordId) n
      ];
    } catch (_) {
      refusals = const [];
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _syncSub?.cancel();
    reasonsText.dispose();
    resolutionText.dispose();
    prodUi.dispose();
    super.dispose();
  }

  Future<void> refreshCars() async {
    try {
      cars = await imi.cars(recordId);
    } catch (_) {
      // the list is only shown; no signal or no CARs yet is not an error on this screen
    }
  }

  /// The form the rules judge the day by: the day's own definition, already carrying the day's pinned numbers (formFor).
  Map<String, dynamic> get evalForm => {...?form?.raw};

  /// The day's effective numbers (server snapshot or pinned on this phone), as put on the form by formFor.
  Map<String, dynamic> get settings => (formRaw?['settings'] as Map?)?.cast<String, dynamic>() ?? (rec == null ? const {} : view.settings);

  /// The fingerprint of the answers now, over the same form the services send it with. null when the form is not on this phone.
  String? get fingerprint {
    final f = formRaw;
    if (f == null || rec == null) return null;
    final chillers = rec!.data['chillers'];
    final values = (rec!.data['values'] as Map?) ?? const {};
    final m = _fhMemo;
    if (m != null && identical(m.$1, f) && m.$2 == chillers && deepSame(m.$3, values)) return m.$4;
    String? fh;
    try {
      fh = morningFingerprint(f, chillers, values);
    } catch (_) {
      fh = null;
    }
    _fhMemo = (f, chillers, values, fh);
    return fh;
  }

  (Map, Object?, Map, String?)? _fhMemo;

  /// The latest decision is out of date: the services say so (decision_stale), or the answers changed after it was recorded.
  bool get decisionStale {
    if (rec == null) return false;
    if (view.stale) return true;
    final fh = view.latest?['fh'];
    final now = fingerprint;
    return fh != null && now != null && fh != now;
  }

  /// Why the Morning cannot be closed now (screens.js: a decision, not out of date, everything answered). null = it can.
  String? get closeBlocker {
    if (rec == null) return 'Loading';
    if (view.latest == null) return 'Record the decision first.';
    if (decisionStale) return 'Answers changed after the decision — record it again.';
    if (!complete) {
      final n = stillMissing.length;
      return n > 0 ? '$n item${n == 1 ? '' : 's'} still missing.' : 'The Morning can be closed only when everything is answered.';
    }
    return null;
  }

  /// The close is saved on this phone but the server has not accepted it yet.
  bool get closePending {
    if (!closed) return false;
    final c = rec!.data['closed'];
    final id = c is Map ? c['message_id'] : null;
    final waiting = (rec!.data['waiting_to_send'] as List?) ?? const [];
    return id != null && waiting.contains(id);
  }

  /// The server refused this day's close (the services undid it): the plain sentence to show, or null.
  String? get closeRefusal {
    for (final n in refusals.reversed) {
      if ((n['message'] as Map?)?['type'] == 'morning.close') return (n['sentence'] ?? n['reason_code'] ?? 'Not accepted').toString();
    }
    return null;
  }

  /// What the rules get as answers: the whole day data (values, chillers, settings, server snapshot), as MorningRulesImpl accepts.
  Map<String, dynamic> get evalAnswers => {
        ...rec!.data,
        'values': view.values,
        'chillers': view.chillers,
      };

  /// What the last evaluation was made from: (form, values, chillers, the day's pinned numbers).
  (FormDef, Map, Object?, Object?)? _evalKey;

  void _evaluate() {
    if (form == null || rec == null) return;
    final r = rules;
    if (r is MorningRulesImpl) {
      // The rules read only the form, the answers, the chillers and the pinned numbers (MorningRulesImpl.resolve): when none of them
      // changed, the findings and the decision state are the same. Otherwise ONE evaluation gives all three results.
      final values = view.values, chillers = view.chillers, pinned = daySettings(rec!.data);
      final k = _evalKey;
      if (k != null && identical(k.$1, form) && k.$3 == chillers && deepSame(k.$2, values) && deepSame(k.$4, pinned)) return;
      _evalKey = null;
      try {
        final res = r.evaluateAll(evalForm, evalAnswers);
        findings = Findings([...res.findings, ...res.slotFindings.where((f) => f.itemId.contains('#'))]);
        decision = res.decision;
        _evalKey = (form!, values, chillers, pinned);
        return;
      } catch (_) {
        // one of the results failed: each is worked out on its own below, with its own fallback, as before
      }
    }
    _evaluateEach();
  }

  /// The rules called one by one (any MorningRules, or when the single evaluation failed).
  void _evaluateEach() {
    final all = <RuleFinding>[];
    try {
      all.addAll(rules.evaluate(evalForm, evalAnswers));
    } catch (_) {}
    try {
      // Per-row findings (each reading row, chiller, lot) when the rules offer them (MorningRulesImpl.slotFindings; not on the interface).
      final dynamic r = rules;
      final List<dynamic> slots = r.slotFindings(evalForm, evalAnswers) as List<dynamic>;
      all.addAll(slots.whereType<RuleFinding>().where((f) => f.itemId.contains('#')));
    } catch (_) {}
    findings = Findings(all);
    try {
      decision = rules.decisionState(evalForm, evalAnswers);
    } catch (_) {
      decision = const {};
    }
  }

  List<String> list(String k) => ((decision[k] as List?) ?? const []).map((e) => e is Map ? (e['text'] ?? e).toString() : e.toString()).toList();
  bool get complete => decision['complete'] == true;
  bool get mayEnabled => (decision['mayEnabled'] ?? decision['complete']) == true;
  bool get mayNeedsReasons => (decision['mayNeedsReasons'] ?? list('fails').isNotEmpty) == true;
  List<String> get stillMissing => decision.containsKey('still_missing') ? list('still_missing') : [...list('missing'), ...list('am_missing')];

  void _set(DayRecord r) {
    rec = r;
    _evaluate();
    if (!_disposed) notifyListeners();
  }

  /// "Record: resolved" for the latest may NOT: saved on the day by the services, so the day no longer needs a resolution.
  Future<bool> resolve(BuildContext context, String text) async {
    final m = await guarded(context, () => imi.send(recordId, 'resolution.record', {'text': text}), done: 'Recorded: resolved');
    if (m == null) return false;
    try {
      _set(await imi.day(recordId));
    } catch (_) {}
    return true;
  }

  /// Saves one answer. Nothing is sent when the answer is already the current value (a second tap on the chosen Yes, a rebuild, a
  /// field left unchanged) or the same answer is being saved right now.
  Future<void> setAnswer(BuildContext context, String key, dynamic value) async {
    if (closed || rec == null) return;
    final k = key.contains('#') ? key : '$key#1';
    final want = answerShape(value);
    final cur = view.value(k);
    if (sameAnswer(cur, want)) return;
    // A picked answer (Yes/No, a choice) equal to the current one, even when the server's copy carries more fields.
    if (want is Map && want.length == 1 && want.containsKey('answer') && cur is Map && sameAnswer(cur['answer'], want['answer'])) return;
    if (_saving.containsKey(k) && sameAnswer(_saving[k], want)) return;
    _saving[k] = want;
    try {
      final r = await guarded(context, () => imi.setAnswer(recordId, key, value));
      if (r != null) _set(r);
    } finally {
      if (sameAnswer(_saving[k], want)) _saving.remove(k);
    }
  }

  /// The stored shape of an answer, as the services store it (a Map as-is; bool -> {answer: yes|no}; num -> {value}; text -> {answer}).
  static dynamic answerShape(dynamic value) {
    if (value == null || value is Map) return value;
    if (value is bool) return {'answer': value ? 'yes' : 'no'};
    if (value is num) return {'value': value.toString()};
    return {'answer': value.toString()};
  }

  /// Exact deep equality of JSON-like values (maps, lists; anything else with ==).
  static bool deepSame(Object? a, Object? b) {
    if (identical(a, b)) return true;
    if (a is Map && b is Map) {
      if (a.length != b.length) return false;
      for (final e in a.entries) {
        if (!b.containsKey(e.key) || !deepSame(e.value, b[e.key])) return false;
      }
      return true;
    }
    if (a is List && b is List) {
      if (a.length != b.length) return false;
      for (var i = 0; i < a.length; i++) {
        if (!deepSame(a[i], b[i])) return false;
      }
      return true;
    }
    if (a is Map || b is Map || a is List || b is List) return false;
    return a == b;
  }

  /// Deep equality of two stored answers (maps, lists, scalars compared as text).
  static bool sameAnswer(dynamic a, dynamic b) {
    if (a == null || b == null) return a == null && b == null;
    if (a is Map && b is Map) {
      if (a.length != b.length) return false;
      for (final e in a.entries) {
        if (!b.containsKey(e.key) || !sameAnswer(e.value, b[e.key])) return false;
      }
      return true;
    }
    if (a is List && b is List) {
      if (a.length != b.length) return false;
      for (var i = 0; i < a.length; i++) {
        if (!sameAnswer(a[i], b[i])) return false;
      }
      return true;
    }
    if (a is Map || b is Map || a is List || b is List) return false;
    return a.toString() == b.toString();
  }

  Future<bool> decide(BuildContext context, {required bool may, String? reasons}) async {
    final r = await guarded(context, () => imi.decide(recordId, may: may, reasons: reasons),
        done: may ? 'Recorded: Slaughter MAY commence' : 'Recorded: Slaughter may NOT commence');
    if (r != null) _set(r);
    return r != null;
  }

  /// Submit and close with the finger signature (the server refuses a close without one: signature_required).
  Future<bool> close(BuildContext context, {required String signaturePng, String? otherIssues}) async {
    final r = await guarded(context, () => imi.closeDaySigned(recordId, signaturePng: signaturePng, otherIssues: otherIssues),
        done: 'Saved on this device. It is sent to FSA when there is signal.');
    if (r != null) {
      await _refreshRefusals();
      _set(r);
    }
    return r != null;
  }

  Future<Map<String, dynamic>?> raiseNc(BuildContext context,
      {required String level, required String description, Map<String, dynamic> extra = const {}}) async {
    final r = await guarded(context, () => imi.raiseNonConformance(recordId, level: level, description: description, extra: extra),
        done: 'Non-conformance saved on this device. It is sent to FSA when there is signal.');
    if (r != null) {
      try {
        rec = await imi.day(recordId);
      } catch (_) {}
      await refreshCars();
      _evaluate();
      if (!_disposed) notifyListeners();
    }
    return r;
  }
}
