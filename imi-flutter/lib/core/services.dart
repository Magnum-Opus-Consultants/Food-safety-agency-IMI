// THE SHARED CONTRACT between the agents building this app.
// - Core/sync agent: implements ImiServices in lib/sync/ (class ImiServicesImpl) on top of lib/core/api_client.dart.
// - Security agent: implements PinService in lib/security/.
// - Rules agent: implements MorningRules in lib/rules/.
// - UI agent: codes ONLY against these interfaces (plus FakeServices in lib/core/fake_services.dart for running the UI alone).
// Change this file only by ADDING members (never renaming/removing) so other agents' code keeps compiling.
// Maps are the server's JSON as-is (see imi-flutter-spec/PHONE-API-CONTRACT.md and the web phone code) so nothing is lost.

/// Who is signed in (from the server's sign-in answer).
class Session {
  final String personId;
  final String loginHint;
  final String displayName;
  final List<String> roles;
  final List<Map<String, dynamic>> assignments; // {role, scope_type, scope_value}
  const Session({required this.personId, required this.loginHint, required this.displayName, required this.roles, required this.assignments});
}

/// One abattoir the inspector may work at.
class AbattoirRef {
  final String id;     // server id
  final String code;   // e.g. PR-ALPHA
  final String name;
  final String speciesGroup; // red_meat / poultry
  const AbattoirRef({required this.id, required this.code, required this.name, required this.speciesGroup});
}

/// A day record on this device (open or closed). `data` holds the full local state the web phone keeps for a day.
class DayRecord {
  final String recordId;
  final String abattoirId;
  final String date; // yyyy-mm-dd, Africa/Johannesburg
  final Map<String, dynamic> data;
  const DayRecord({required this.recordId, required this.abattoirId, required this.date, required this.data});
}

class SyncStatus {
  final int pending;       // messages in the outbox not yet accepted
  final int refused;       // messages the server refused (need attention)
  final DateTime? lastSync;
  final bool online;
  final String? lastError;
  const SyncStatus({required this.pending, required this.refused, this.lastSync, required this.online, this.lastError});
}

class ImiException implements Exception {
  final String code;     // server refusal code or 'network', 'auth', ...
  final String message;  // plain English for the user
  ImiException(this.code, this.message);
  @override
  String toString() => message;
}

/// Everything the screens need. All writes save on the device FIRST (outbox) and return; sync happens in the background.
abstract class ImiServices {
  Future<void> init();

  // ---- sign-in (needs signal, once) ----
  Session? get session;
  Future<Session> signIn(String login, String password);
  Future<void> signOut();

  // ---- reference data cached on the device ----
  Future<List<AbattoirRef>> abattoirs();
  Future<Map<String, dynamic>?> currentForm(String abattoirId); // the published form definition JSON for that abattoir's species
  Future<List<Map<String, dynamic>>> fsaStaff();                // picklist

  // ---- days ----
  Future<List<DayRecord>> days();                                  // this person's days on this device, newest first
  Future<DayRecord> openDay(String abattoirId, String date);
  Future<DayRecord> day(String recordId);
  /// Set one answer on the Morning/Production form (itemId from the form definition). value: num/String/bool/Map/null.
  Future<DayRecord> setAnswer(String recordId, String itemId, dynamic value);
  /// "Slaughter MAY / may NOT commence". reasons required for mayNot.
  Future<DayRecord> decide(String recordId, {required bool may, String? reasons});
  Future<DayRecord> closeDay(String recordId, {String? otherIssues});

  // ---- non-conformances / CARs ----
  Future<Map<String, dynamic>> raiseNonConformance(String recordId, {required String level, required String description, Map<String, dynamic> extra = const {}});
  Future<List<Map<String, dynamic>>> cars(String recordId);

  // ---- sync ----
  Stream<SyncStatus> get syncStatus;
  /// The latest status sent on [syncStatus] (the stream does not replay it), so a screen opened between syncs shows it at once.
  SyncStatus? get lastSyncStatus => null;
  Future<void> syncNow();

  // ---- ADDED by the core/sync agent (web-phone features the members above do not cover) ----
  /// Open a day for a named shift (the web phone's shift box; openDay uses 'Shift 1'). date must be today (Africa/Johannesburg).
  Future<DayRecord> openShift(String abattoirId, String date, String shift);
  /// The server's open days at this person's abattoirs (D8: join instead of opening a second record). Empty with no signal.
  Future<List<Map<String, dynamic>>> openDays();
  /// Join a day from openDays() (no day.open is sent; the server's answers are fetched).
  Future<DayRecord> joinDay(Map<String, dynamic> openDay);
  /// Close the Morning with the finger signature (PNG data URL 'data:image/png;base64,...'); the server refuses a close without one.
  Future<DayRecord> closeDaySigned(String recordId, {required String signaturePng, String? otherIssues});
  /// Any other message the web phone sends (resolution.record, line.release, correction.request, morning.resign, ca.record, ca.signoff,
  /// disease.notify, disease.report, nc.issue, nc.reply, nc.receipt, nc.check, nc.due_change). Saved with the outbox like everything else.
  /// recordId: the day (for a CAR of an earlier day: THAT day's record id). Returns the outbox message, or throws ImiException.
  Future<Map<String, dynamic>> send(String recordId, String type, Map<String, dynamic> payload);
  /// The "Not accepted" lines still shown ({message, reason_code, sentence, notSent?}); sentence is plain English.
  Future<List<Map<String, dynamic>>> notAccepted();
  /// "I have read these" (a stop that was NOT SENT stays).
  Future<void> clearNotAccepted();
  /// The latest in-app notifications ({text, at, record_id}) fetched with the last sync.
  List<Map<String, dynamic>> get notifications;
  /// PIN lock-out (page.js): forget the saved sign-in/pass and the staff list on this phone, KEEP the outbox and the days. No network.
  Future<void> localSignOut();

  // ---- ADDED (review fixes) ----
  /// The form [recordId] is judged by: the day's OWN form version with the day's pinned numbers (rules/day_form.dart formForDay),
  /// never simply the abattoir's current form. The fingerprint sent with a decision or a close is made over this same form.
  /// null when that form version is not on this phone yet.
  Future<Map<String, dynamic>?> formFor(String recordId);

  // ---- ADDED (performance) ----
  /// A number that changes whenever anything the screens read (the days, the outbox and its refusals, the set-up, the sign-in, the
  /// forms, the notifications) may have changed. The same number as at the last read = a read now gives the same answers, so a
  /// screen may skip it (a sync event that only changed "online"). null = not tracked: read again on every event.
  int? get dataRevision => null;

  // ---- ADDED (Production, build spec of 29 Nov 2026) ----
  /// The production definition (RM-PRODUCTION: species, condition and offal lists, limits, checks per tier) for the abattoir's species
  /// group, as GET /api/v1/production/definition serves it, cached on the device (works offline after one sync). null = not here yet.
  Future<Map<String, dynamic>?> productionDefinition(String abattoirId) async => null;

  /// The abattoir's production set-up: {tier, species_group, lines: [{line_no, name, species}]} (lines in the set-up's order).
  /// null = not known on this device.
  Future<Map<String, dynamic>?> productionSetup(String abattoirId) async => null;

  /// One production entry: `entry.set` {item_key, slot, data}; data null removes the row. Saved on the device first (with its outbox
  /// message), sent when there is signal, as every Morning answer. Refused at once (nothing queued) on a closed day
  /// (`record_closed`) and while "may NOT commence" stands (`instruction_active`).
  Future<DayRecord> setProduction(String recordId, String itemKey, int slot, Map<String, dynamic>? data) =>
      throw ImiException('not_supported', 'Production cannot be recorded in this version.');

  /// The abattoir's vets the inspector may enter a detained carcass's decision for ({person_id, display_name}); empty when unknown.
  Future<List<Map<String, dynamic>>> vets(String abattoirId) async => const [];
}

/// PIN that opens the app on this device (checked on the device only).
abstract class PinService {
  Future<bool> hasPin(String ownerKey);
  Future<void> setPin(String ownerKey, String pin);       // throws ImiException('pin_format', ...) if not valid
  /// true = correct. After too many wrong tries the owner's local data is locked/wiped as the web phone does.
  Future<bool> checkPin(String ownerKey, String pin);
  Future<int> failsLeft(String ownerKey);
  Future<void> clear(String ownerKey);
}

/// A rule finding on the Morning form.
class RuleFinding {
  final String itemId;
  final String level; // 'ok' | 'warn' | 'fail' | 'missing'
  final String message;
  const RuleFinding({required this.itemId, required this.level, required this.message});
}

/// Port of frontend/lib/rules/morning.mjs: same inputs, same outputs, same shared test vectors as the server.
abstract class MorningRules {
  List<RuleFinding> evaluate(Map<String, dynamic> form, Map<String, dynamic> answers);
  /// Whether the "may commence" decision is allowed / what it needs, per the rules.
  Map<String, dynamic> decisionState(Map<String, dynamic> form, Map<String, dynamic> answers);
}
