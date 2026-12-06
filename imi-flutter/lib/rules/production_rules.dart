// PRODUCTION rules (Production build spec, 29 Nov 2026; Louis's design "IMI phone - three-part day (12 Nov 2026).html": issues(),
// stunOver, bleedFlag, checksFor, UNIT_FACTOR). Pure functions, no clock unless one is passed in.
//
// Everything that can change is DATA: the production definition (RM-PRODUCTION, served by the back end and cached on the phone) gives
// the species, their unit factors and hints, the condition and offal lists, the limits (stun-to-bleed maximum, bleeding minimums), the
// checks per tier, the post-mortem question, the notifiable trigger list and the notes. The abattoir's set-up gives the tier and lines.
//
// The day's production entries are kept on the phone as {"item_key#slot": data} (data = the `data` of the entry.set message; a removed
// row is absent). The slots follow the spec's table: count = line*100 + species index, check = line*100 + check index, rows 1..500.
import 'morning_rules.dart' as mr show parseReading;

// ---------------------------------------------------------------- item keys and slots (the spec's message table)

const kCount = 'prod.count';
const kCarcass = 'prod.carcass_condemnation';
const kOffal = 'prod.offal_condemnation';
const kPostMortem = 'prod.post_mortem_done';
const kCheck = 'prod.scheduled_check';
const kStun = 'prod.stun_to_bleed';
const kBleed = 'prod.bleeding';
const kDetained = 'prod.detained';
const kProdNotifiable = 'prod.notifiable';
const kComplete = 'prod.complete';

/// The highest row number of a row item (carcass and offal condemnations, samples, detained carcasses).
const int maxRow = 500;

/// Head count limits (spec: head int 0..100000).
const int maxHead = 100000;

/// Stun-to-bleed seconds and bleeding time accepted by the server (spec: 0 < seconds <= 600; 0 < value <= 120).
const num maxStunSeconds = 600;
const num maxBleedValue = 120;

/// Text limits of the detained carcass (the NC fields: a short reference, a description).
const int maxCarcassNo = 40;
const int maxDetainedReason = 4000;

bool isProductionKey(String? itemKey) => itemKey != null && itemKey.startsWith('prod.');

int countSlot(int line, int speciesIndex) => line * 100 + speciesIndex;
int checkSlot(int line, int checkIndex) => line * 100 + checkIndex;

// ---------------------------------------------------------------- the definition

class ProdSpecies {
  final String code;
  final String label;
  final num unitFactor;
  final String unitHint;
  const ProdSpecies({required this.code, required this.label, required this.unitFactor, required this.unitHint});

  /// The short name the design shows on chips and lists ("Pigs (porkers)" -> "Pigs").
  String get short => shortSpecies(label);

  /// Units per head. The hint is the regulation's own ratio ("6 = 1 unit"); unit_factor 0.1667 is only its rounding, and 600 sheep
  /// must be 100 units, not 100.02 (as the server and the website count). So the hint is used when it reads "<n> = <m> unit(s)".
  num get perHead {
    final m = RegExp(r'^\s*(\d+)\s*=\s*(\d+)\s*units?\s*$').firstMatch(unitHint);
    if (m != null && int.parse(m[1]!) > 0) return int.parse(m[2]!) / int.parse(m[1]!);
    return unitFactor;
  }

  /// The units of [head] animals, to 2 decimals at most (60 sheep = 10, 7 sheep = 1.17).
  num unitsOf(int head) {
    final u = (head * perHead * 100).round() / 100;
    return u == u.roundToDouble() ? u.round() : u;
  }
}

/// "Pigs (porkers)" -> "Pigs"; a name without brackets is kept.
String shortSpecies(String name) => name.replaceFirst(RegExp(r'\s*\(.*\)\s*$'), '');

class ProdCheck {
  final String id;
  final String name;
  final String when;
  final String unit;

  /// Whether the check is due now as the definition says it; null = worked out from [when] ([checkDue]).
  final bool? due;
  const ProdCheck({required this.id, required this.name, required this.when, required this.unit, this.due});
}

List<String> _strings(dynamic l) => l is List ? [for (final x in l) if (x != null) x.toString()] : const <String>[];

num? _num(dynamic v) => v is num ? v : (v is String ? num.tryParse(v) : null);

class ProductionDef {
  final Map<String, dynamic> raw;
  final String code;
  final int? versionNo;
  final String speciesGroup;
  final List<ProdSpecies> species;
  final String conditionsSource;
  final List<String> conditions;
  final List<String> offalItems;
  final num? stunMax;
  final String stunRegulation;
  final String bleedUnit;
  final Map<String, num> bleedMin;
  final String bleedNote;
  final String bleedRegulation;
  final int maxDecimals;
  final Map<String, List<ProdCheck>> checks;
  final String postMortemQuestion;
  final List<String> notifiableTrigger;
  final String detainedNote;
  final String samplingNote;

  ProductionDef._(this.raw,
      {required this.code,
      required this.versionNo,
      required this.speciesGroup,
      required this.species,
      required this.conditionsSource,
      required this.conditions,
      required this.offalItems,
      required this.stunMax,
      required this.stunRegulation,
      required this.bleedUnit,
      required this.bleedMin,
      required this.bleedNote,
      required this.bleedRegulation,
      required this.maxDecimals,
      required this.checks,
      required this.postMortemQuestion,
      required this.notifiableTrigger,
      required this.detainedNote,
      required this.samplingNote});

  /// The definition as the server serves it (also accepted wrapped as {definition: {...}}). null when it is not a definition.
  static ProductionDef? parse(Map? m) {
    if (m == null) return null;
    Map d = m;
    if (d['species'] is! List && d['definition'] is Map) d = d['definition'] as Map;
    final sp = d['species'];
    if (sp is! List || sp.isEmpty) return null;
    final species = <ProdSpecies>[
      for (final s in sp)
        if (s is Map && s['code'] != null)
          ProdSpecies(
            code: s['code'].toString(),
            label: (s['label'] ?? s['code']).toString(),
            unitFactor: _num(s['unit_factor']) ?? 1,
            unitHint: (s['unit_hint'] ?? '').toString(),
          )
        else if (s is String)
          ProdSpecies(code: s, label: s, unitFactor: 1, unitHint: ''),
    ];
    final cond = d['conditions'];
    final lim = (d['limits'] is Map ? d['limits'] as Map : const {});
    final bm = lim['bleed_min'] is Map ? lim['bleed_min'] as Map : const {};
    final ch = d['checks'] is Map ? d['checks'] as Map : const {};
    List<ProdCheck> checksOf(dynamic l) => [
          for (final c in (l is List ? l : const []))
            if (c is Map && c['id'] != null)
              ProdCheck(
                id: c['id'].toString(),
                name: (c['name'] ?? c['id']).toString(),
                when: (c['when'] ?? '').toString(),
                unit: (c['unit'] ?? '').toString(),
                due: c['due'] is bool ? c['due'] as bool : null,
              ),
        ];
    return ProductionDef._(
      {for (final e in d.entries) e.key.toString(): e.value},
      code: (d['code'] ?? 'RM-PRODUCTION').toString(),
      versionNo: _num(d['version_no'])?.toInt(),
      speciesGroup: (d['species_group'] ?? 'red_meat').toString(),
      species: species,
      conditionsSource: cond is Map ? (cond['source'] ?? '').toString() : '',
      conditions: cond is Map ? _strings(cond['items']) : _strings(cond),
      offalItems: _strings(d['offal_items']),
      stunMax: _num(lim['stun_max_seconds']),
      stunRegulation: (lim['stun_regulation'] ?? '').toString(),
      bleedUnit: (lim['bleed_unit'] ?? 'minutes').toString(),
      bleedMin: {for (final e in bm.entries) if (_num(e.value) != null) e.key.toString(): _num(e.value)!},
      bleedNote: (lim['bleed_note'] ?? '').toString(),
      bleedRegulation: (lim['bleed_regulation'] ?? 'regulation 75').toString(),
      maxDecimals: _num(lim['max_decimals'])?.toInt() ?? 2,
      checks: {for (final t in const ['low', 'medium', 'high']) t: checksOf(ch[t])},
      postMortemQuestion: (d['post_mortem_question'] ?? 'Post-mortem inspection done on all carcasses on this line today?').toString(),
      notifiableTrigger: _strings(d['notifiable_trigger']),
      detainedNote: (d['detained_note'] ?? '').toString(),
      samplingNote: (d['sampling_note'] ?? '').toString(),
    );
  }

  /// 1-based index of a species in the definition's order (the count slot uses it); 0 when it is not in the definition.
  int speciesIndex(String code) {
    for (var i = 0; i < species.length; i++) {
      if (species[i].code == code) return i + 1;
    }
    return 0;
  }

  ProdSpecies? speciesOf(String code) {
    for (final s in species) {
      if (s.code == code) return s;
    }
    return null;
  }

  String shortName(String code) => speciesOf(code)?.short ?? shortSpecies(code);
  String label(String code) => speciesOf(code)?.label ?? code;
  /// Units per head, from the regulation's ratio in the hint ([ProdSpecies.perHead]).
  num unitFactor(String code) => speciesOf(code)?.perHead ?? 1;

  /// The units of [head] animals of a species, to 2 decimals at most ([ProdSpecies.unitsOf]).
  num unitsOf(String code, int head) => speciesOf(code)?.unitsOf(head) ?? head;

  List<ProdCheck> checksFor(String tier) => checks[tier] ?? const [];

  /// The species with no bleeding minimum (no flag is ever raised for them).
  List<String> get noBleedLimit => [for (final s in species) if (!bleedMin.containsKey(s.code)) s.code];
}

// ---------------------------------------------------------------- the abattoir's set-up

class ProdLine {
  final int lineNo;
  final String name;
  final List<String> species;
  const ProdLine({required this.lineNo, required this.name, required this.species});
}

class ProdSetup {
  final String tier; // low / medium / high
  final String speciesGroup;
  final List<ProdLine> lines;
  const ProdSetup({required this.tier, required this.speciesGroup, required this.lines});

  static const empty = ProdSetup(tier: 'low', speciesGroup: 'red_meat', lines: []);

  /// From the set-up's abattoir ({tier, species_group, lines: [{line_no, name, species}]}). An older server's lines without line_no
  /// are numbered in their order (1-based), as the spec's "set-up order".
  static ProdSetup parse(Map? m) {
    if (m == null) return empty;
    final t = (m['tier'] ?? 'low').toString();
    final lines = <ProdLine>[];
    final l = m['lines'];
    if (l is List) {
      for (var i = 0; i < l.length; i++) {
        final x = l[i];
        if (x is! Map) continue;
        lines.add(ProdLine(
          lineNo: _num(x['line_no'])?.toInt() ?? i + 1,
          name: (x['name'] ?? 'Line ${i + 1}').toString(),
          species: _strings(x['species']),
        ));
      }
    }
    return ProdSetup(
      tier: const {'low', 'medium', 'high'}.contains(t) ? t : 'low',
      speciesGroup: (m['species_group'] ?? 'red_meat').toString(),
      lines: lines,
    );
  }

  ProdLine? line(int lineNo) {
    for (final l in lines) {
      if (l.lineNo == lineNo) return l;
    }
    return null;
  }

  String lineName(int lineNo) => line(lineNo)?.name ?? 'Line $lineNo';
}

// ---------------------------------------------------------------- the day's entries

class ProdRow {
  final int slot;
  final Map<String, dynamic> data;
  const ProdRow(this.slot, this.data);
  int get line => _num(data['line'])?.toInt() ?? 0;
  String get species => (data['species'] ?? '').toString();
  bool get none => data['none'] == true;
  int get number => _num(data['number'])?.toInt() ?? 0;
}

class ProdEntries {
  /// "item_key#slot" -> data.
  final Map<String, Map<String, dynamic>> byKey;
  const ProdEntries(this.byKey);

  static ProdEntries of(Map? prod) => ProdEntries({
        if (prod != null)
          for (final e in prod.entries)
            if (e.value is Map) e.key.toString(): (e.value as Map).cast<String, dynamic>(),
      });

  bool get isEmpty => byKey.isEmpty;

  Map<String, dynamic>? at(String itemKey, int slot) => byKey['$itemKey#$slot'];

  /// The rows of an item, by slot.
  List<ProdRow> rows(String itemKey) {
    final out = <ProdRow>[];
    for (final e in byKey.entries) {
      final i = e.key.lastIndexOf('#');
      if (i <= 0 || e.key.substring(0, i) != itemKey) continue;
      final s = int.tryParse(e.key.substring(i + 1));
      if (s != null) out.add(ProdRow(s, e.value));
    }
    out.sort((a, b) => a.slot.compareTo(b.slot));
    return out;
  }

  /// The head count recorded for a line and species (0 when none).
  int head(ProductionDef def, int line, String species) {
    final idx = def.speciesIndex(species);
    if (idx == 0) return 0;
    return _num(at(kCount, countSlot(line, idx))?['head'])?.toInt() ?? 0;
  }

  /// Whether a head count was typed for the line and species (also a 0).
  bool hasHead(ProductionDef def, int line, String species) {
    final idx = def.speciesIndex(species);
    return idx != 0 && at(kCount, countSlot(line, idx)) != null;
  }

  List<ProdRow> carcassRows({int? line, String? species}) =>
      [for (final r in rows(kCarcass)) if (!r.none && (line == null || r.line == line) && (species == null || r.species == species)) r];

  List<ProdRow> offalRows({int? line, String? species}) =>
      [for (final r in rows(kOffal)) if (!r.none && (line == null || r.line == line) && (species == null || r.species == species)) r];

  /// The "No carcasses condemned today" row of a line and species, or null.
  ProdRow? noneCarcass(int line, String species) {
    for (final r in rows(kCarcass)) {
      if (r.none && r.line == line && r.species == species) return r;
    }
    return null;
  }

  ProdRow? noneOffal(int line, String species) {
    for (final r in rows(kOffal)) {
      if (r.none && r.line == line && r.species == species) return r;
    }
    return null;
  }

  int carcasses(int line, String species) => carcassRows(line: line, species: species).fold(0, (a, r) => a + r.number);
  int offal(int line, String species) => offalRows(line: line, species: species).fold(0, (a, r) => a + r.number);

  /// The post-mortem answer of a line ('yes' / 'no'), or null.
  String? postMortem(int line) => at(kPostMortem, line)?['answer']?.toString();

  /// The answer to a scheduled check ({ok, value}) of a line, or null.
  Map<String, dynamic>? check(int line, int checkIndex) => at(kCheck, checkSlot(line, checkIndex));

  Map<String, dynamic>? get notifiable => at(kProdNotifiable, 1);
  bool get complete => at(kComplete, 1)?['done'] == true;

  /// Any production entry at all (the part is "In progress").
  bool get started => byKey.keys.any((k) => !k.startsWith('$kComplete#'));
}

/// The next free row of an item: one after the highest row in use, so rows stay in the order they were added; when that would pass
/// [maxRow], the lowest row not in use. 0 = no row is free.
int nextFreeRow(ProdEntries e, String itemKey) {
  final used = {for (final r in e.rows(itemKey)) r.slot};
  var hi = 0;
  for (final s in used) {
    if (s > hi) hi = s;
  }
  if (hi < maxRow) return hi + 1;
  for (var s = 1; s <= maxRow; s++) {
    if (!used.contains(s)) return s;
  }
  return 0;
}

// ---------------------------------------------------------------- the flags (never a refusal: shown in red, a non-conformance offered)

/// Stun-to-bleed over the definition's maximum (red meat regulation 74(1): 60 s). The stopwatch rounds UP, so 60.001 s shows 60.01 s
/// and is flagged (Louis, 12 Nov 2026).
bool stunOver(num seconds, ProductionDef def) => def.stunMax != null && seconds > def.stunMax!;

/// The bleeding minimum of a species, or null (no limit: no flag; goats are not named in regulation 75).
num? bleedLimit(String species, ProductionDef def) => def.bleedMin[species];

/// Bleeding below the minimum (regulation 75 as it reads; "minimum or maximum: to be confirmed with McAuley").
bool bleedBelow(String species, num value, ProductionDef def) {
  final l = bleedLimit(species, def);
  return l != null && value < l;
}

/// More whole carcasses condemned than slaughtered (a species of a line).
bool condemnedMoreThanSlaughtered(int head, int carcasses) => carcasses > head;

// ---------------------------------------------------------------- numbers

/// The stopwatch time (microseconds) in hundredths of a second, rounded UP, never down: stun-to-bleed is a MAXIMUM, so a time
/// measured over the limit always stays over it (integer arithmetic: no float can round it under).
int ceilHundredths(int micros) => micros <= 0 ? 0 : (micros + 9999) ~/ 10000;

/// Hundredths of a second as the JSON number sent (6124 -> 61.24).
num secondsOf(int hundredths) => hundredths % 100 == 0 ? hundredths ~/ 100 : hundredths / 100;

/// A typed decimal (a comma is accepted and becomes a dot) as a JSON number, or the reason it is refused: 'empty', 'not_a_number',
/// 'too_many_decimals'.
({num? value, String? error}) parseDecimal(String? text, {int maxDecimals = 2}) {
  final (s, err) = mr.parseReading(text, maxDecimals);
  if (err != null || s == null) return (value: null, error: err ?? 'not_a_number');
  return (value: num.parse(s), error: null);
}

/// A typed whole number (spaces ignored), or null when it is not one (empty is null too; see [isBlank]).
int? parseWhole(String? text) {
  final c = (text ?? '').replaceAll(RegExp(r'\s'), '');
  if (!RegExp(r'^\d{1,9}$').hasMatch(c)) return null;
  return int.parse(c);
}

bool isBlank(String? text) => (text ?? '').trim().isEmpty;

/// A number as Louis's design and the website show it (the design's fmt(): en-ZA): at most 2 decimals, trailing zeros dropped, a
/// DECIMAL COMMA and a space between thousands (1.1669 -> "1,17", 12.0 -> "12", 1250 -> "1 250"). Decision of 29 Nov 2026: the app
/// follows the design, the website and the server's ledger words (it showed a decimal point before). Typed numbers may use either.
String fmtNum(num n) {
  final r = (n * 100).round() / 100;
  final parts = r.abs().toStringAsFixed(2).split('.');
  final whole = parts[0].replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ' ');
  final frac = parts[1].replaceFirst(RegExp(r'0+$'), '');
  final s = '$whole${frac.isNotEmpty ? ',$frac' : ''}';
  return r < 0 && s != '0' ? '−$s' : s;
}

/// Seconds as the design shows them: always 2 decimals, decimal comma ("61,24 s").
String fmtSec(num s) => '${s.toStringAsFixed(2).replaceFirst('.', ',')} s';

String unitWord(num n) => n == 1 ? 'unit' : 'units';

/// [n] rounded to 2 decimals, as a number (for the word "unit" / "units" next to a formatted number).
num round2(num n) => (n * 100).round() / 100;

/// "12 head = 12 units" for a set of {species: head}.
String countText(ProductionDef def, Map<String, int> heads) {
  var total = 0;
  num units = 0;
  heads.forEach((sp, h) {
    total += h;
    units += def.unitsOf(sp, h);
  });
  units = (units * 100).round() / 100;
  return '$total head = ${fmtNum(units)} ${unitWord(round2(units))}';
}

/// "12 head = 12 units" for one species.
String oneCount(ProductionDef def, String species, int head) {
  final u = def.unitsOf(species, head);
  return '$head head = ${fmtNum(u)} ${unitWord(round2(u))}';
}

// ---------------------------------------------------------------- checks due

/// Whether a scheduled check is due at [now] (South African time, UTC+2): as the definition says when it says so; otherwise from the
/// first time (hh:mm) in its "when" ("08:00", "Every 2 h · next 10:00"): due from that time. A check with no time is due.
bool checkDue(ProdCheck c, DateTime now) {
  if (c.due != null) return c.due!;
  final m = RegExp(r'(\d{1,2}):(\d{2})').firstMatch(c.when);
  if (m == null) return true;
  final sa = now.toUtc().add(const Duration(hours: 2));
  final mins = sa.hour * 60 + sa.minute;
  return mins >= int.parse(m[1]!) * 60 + int.parse(m[2]!);
}

// ---------------------------------------------------------------- what is still open (the design's issues())

/// A draft typed on the counts screen and not added yet (a carcass or offal entry): 'carcass|line|species' or 'offal|line|species'.
String draftKey(String kind, int line, String species) => '$kind|$line|$species';

/// Whether a line has anything recorded (it must then be complete before "Production complete").
bool lineHasEvidence(ProductionDef def, ProdLine line, ProdEntries e, {Set<String> openDrafts = const {}}) {
  final n = line.lineNo;
  if (e.rows(kCarcass).any((r) => r.line == n) || e.rows(kOffal).any((r) => r.line == n)) return true;
  if (line.species.any((sp) => e.head(def, n, sp) > 0)) return true;
  if (e.postMortem(n) != null) return true;
  if (e.rows(kCheck).any((r) => r.line == n)) return true;
  return openDrafts.any((d) => d.split('|').length == 3 && d.split('|')[1] == '$n');
}

/// Everything that still stands in the way of "Production complete", named per line and species, in the design's words and order.
/// Empty = Production may be completed. [openDrafts]: drafts typed and not added ([draftKey]). [now]: the time the due checks are
/// judged at.
List<String> productionIssues({
  required ProductionDef def,
  required ProdSetup setup,
  required ProdEntries entries,
  Set<String> openDrafts = const {},
  required DateTime now,
}) {
  final e = entries;
  final out = <String>[];
  final ev = [for (final l in setup.lines) if (lineHasEvidence(def, l, e, openDrafts: openDrafts)) l];
  if (ev.isEmpty) {
    return const ['Nothing recorded yet: enter the slaughter count for at least one line. ("None condemned" is recorded when you tap it.)'];
  }
  for (final l in ev) {
    final n = l.lineNo;
    final name = l.name;
    final heads = {for (final sp in l.species) sp: e.head(def, n, sp)};
    final total = heads.values.fold(0, (a, b) => a + b);
    final noneTapped = l.species.any((sp) => e.noneCarcass(n, sp) != null || e.noneOffal(n, sp) != null);
    if (total == 0) {
      out.add(noneTapped
          ? '$name: enter the slaughter count. "None condemned today" is already recorded.'
          : '$name: no slaughter count recorded.');
    }
    for (final sp in l.species) {
      final ls = '$name · ${def.shortName(sp)}';
      if (openDrafts.contains(draftKey('carcass', n, sp))) out.add('$ls: a carcass entry is not added yet. Tap "Add carcasses" or "Clear".');
      if (openDrafts.contains(draftKey('offal', n, sp))) out.add('$ls: an offal entry is not added yet. Tap "Add offal" or "Clear".');
      final cn = e.carcasses(n, sp), on = e.offal(n, sp), hn = heads[sp] ?? 0;
      if ((cn > 0 || on > 0) && hn == 0) {
        out.add('$ls: condemnations recorded but no ${def.shortName(sp).toLowerCase()} slaughtered.');
      } else if (condemnedMoreThanSlaughtered(hn, cn)) {
        out.add('$ls: more whole carcasses condemned ($cn) than slaughtered ($hn).');
      }
    }
    if (setup.tier == 'low') {
      if (e.postMortem(n) == null) out.add('$name: answer the post-mortem question.');
    } else {
      final checks = def.checksFor(setup.tier);
      var allDue = true;
      for (var i = 0; i < checks.length; i++) {
        if (checkDue(checks[i], now) && e.check(n, i + 1)?['ok'] == null) allDue = false;
      }
      if (!allDue) out.add('$name: answer the checks that are due.');
    }
  }
  return out;
}

// ---------------------------------------------------------------- totals (End of day, the day screen)

class SpeciesTotal {
  final String species;
  final int head;
  final int carcasses;
  final int offal;
  final num units;
  const SpeciesTotal({required this.species, required this.head, required this.carcasses, required this.offal, required this.units});
}

/// Per species of the definition (its order): head, units, carcasses and offal condemned over all lines; species with nothing left out.
List<SpeciesTotal> speciesTotals(ProductionDef def, ProdSetup setup, ProdEntries e) {
  final out = <SpeciesTotal>[];
  for (final s in def.species) {
    var head = 0, carc = 0, off = 0;
    for (final l in setup.lines) {
      head += e.head(def, l.lineNo, s.code);
    }
    for (final r in e.carcassRows(species: s.code)) {
      carc += r.number;
    }
    for (final r in e.offalRows(species: s.code)) {
      off += r.number;
    }
    if (head == 0 && carc == 0 && off == 0) continue;
    out.add(SpeciesTotal(species: s.code, head: head, carcasses: carc, offal: off, units: s.unitsOf(head)));
  }
  return out;
}

/// The carcass condemnations whose condition is on the notifiable trigger list (they raise the notifiable-disease alert by themselves).
List<ProdRow> triggerCondemnations(ProductionDef def, ProdEntries e) =>
    [for (final r in e.carcassRows()) if (def.notifiableTrigger.contains((r.data['condition'] ?? '').toString())) r];
