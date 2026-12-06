// Read-only views over the services' JSON: the form definition (rendered as data, no hard-coded questions) and a day record.
import '../core/services.dart';

/// One item of a form definition (backend/formdefs/data/*.json).
class FormItem {
  final Map<String, dynamic> raw;
  FormItem(this.raw);
  String get key => raw['item_key'].toString();
  String get section => (raw['section'] ?? 'Other').toString();
  String get label => (raw['label'] ?? key).toString();
  String get kind => (raw['kind'] ?? 'yes_no').toString();
  String? get group => raw['group_key']?.toString();
  bool get perChiller => group == 'per_chiller';
  bool get required => raw['required'] != false;
  String? get failValue => raw['fail_value']?.toString();
  String? get problemValue => raw['problem_value']?.toString();
  String? get area => raw['area']?.toString();
  String get unit => (raw['unit'] ?? '').toString();
  String get direction => (raw['direction'] ?? 'min').toString();
  dynamic get limit => raw['limit_num'];
  int get repeatMin => (raw['repeat_min'] as num?)?.toInt() ?? 1;
  int get repeatMax => (raw['repeat_max'] as num?)?.toInt() ?? 1;
  bool get numberRequired => raw['number_required'] == true;
  bool get photoIfNo => raw['photo_if_no'] == true;
  bool get correctiveAction => raw['corrective_action'] == true;
  String? get help => (raw['help'] ?? raw['help_text'] ?? raw['commence_hint'])?.toString();
  String? get openQuestion => raw['open_question']?.toString();
  List<String> get options => ((raw['options'] as List?) ?? const []).map((e) => e.toString()).toList();
  List<String> get lotFields => ((raw['lot_fields'] as List?) ?? const []).map((e) => e.toString()).toList();
  List<String> get speciesOptions => ((raw['species_options'] as List?) ?? const []).map((e) => e.toString()).toList();
  List<String> get diseaseList => ((raw['disease_list'] as List?) ?? const []).map((e) => e.toString()).toList();
  Map<String, dynamic>? get limitVariants => (raw['limit_variants'] as Map?)?.cast<String, dynamic>();

  /// The answer that is "all in order" for a yes/no item (used by "All OK" per area); null when the item has none.
  String? get okAnswer {
    final bad = failValue ?? problemValue;
    if (bad == 'no') return 'yes';
    if (bad == 'yes') return 'no';
    return null;
  }

  /// Label without the computer hints, for headings.
  String get shortLabel => label.replaceAll(' (Yes = problem)', '');
}

class FormSection {
  final String name;
  final List<FormItem> items;
  FormSection(this.name, this.items);
  bool get isAnteMortem => items.every((i) => i.key.startsWith('am.'));
}

class FormDef {
  final Map<String, dynamic> raw;
  final List<FormItem> items;
  FormDef._(this.raw, this.items);

  /// Accepts the definition as published ({items: [...]}) or wrapped by the API ({definition: {...}} / {body: {...}}).
  static FormDef? parse(Map<String, dynamic>? m) {
    if (m == null) return null;
    Map<String, dynamic> d = m;
    for (final k in ['definition', 'body', 'form']) {
      if (d['items'] is! List && d[k] is Map) d = {...m, ...(d[k] as Map).cast<String, dynamic>()};
    }
    final items = ((d['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => FormItem(e.cast<String, dynamic>()))
        .toList();
    if (items.isEmpty) return null;
    return FormDef._(d, items);
  }

  String get title => (raw['title'] ?? raw['form_code'] ?? 'Form').toString();
  int? get version => (raw['version_no'] as num?)?.toInt();
  bool get placeholder => raw['placeholder'] == true;

  /// Morning items (pre-operational + ante-mortem) and any Production items the definition carries.
  List<FormItem> get morningItems => items.where((i) => !isProduction(i)).toList();
  List<FormItem> get productionItems => items.where(isProduction).toList();
  static bool isProduction(FormItem i) => i.raw['part'] == 'production' || i.key.startsWith('prod.');

  /// Sections in the order they first appear in the definition.
  List<FormSection> sections(List<FormItem> from) {
    final order = <String>[];
    final by = <String, List<FormItem>>{};
    for (final i in from) {
      if (!by.containsKey(i.section)) {
        order.add(i.section);
        by[i.section] = [];
      }
      by[i.section]!.add(i);
    }
    return [for (final s in order) FormSection(s, by[s]!)];
  }
}

/// What the screens read from a DayRecord's `data`. Every key is read defensively; the keys are listed in the report to the sync agent.
class DayView {
  final DayRecord rec;
  DayView(this.rec);
  Map<String, dynamic> get d => rec.data;

  Map<String, dynamic> get values => ((d['values'] ?? d['answers']) as Map?)?.cast<String, dynamic>() ?? const {};
  dynamic value(String k) => values[k];

  int get chillers => (d['chillers'] as num?)?.toInt() ?? ((d['settings'] as Map?)?['chillers'] as num?)?.toInt() ?? 1;
  Map<String, dynamic> get settings => (d['settings'] as Map?)?.cast<String, dynamic>() ?? const {};

  String get abattoirCode => (d['abattoir_code'] ?? '').toString();
  String get abattoirName => (d['abattoir_name'] ?? '').toString();
  String get shift => (d['shift'] ?? '').toString();

  List<Map<String, dynamic>> get decisions {
    final l = d['decisions'];
    if (l is List) return l.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
    final one = d['decision'];
    if (one is Map) return [one.cast<String, dynamic>()];
    return const [];
  }

  Map<String, dynamic>? get latest {
    if (d.containsKey('latest_decision')) return (d['latest_decision'] as Map?)?.cast<String, dynamic>();
    return decisions.isEmpty ? null : decisions.last;
  }

  /// The latest decision is "may NOT" and nothing was resolved yet (from the sync layer; derived here when it is absent).
  bool get needsResolution => d.containsKey('needs_resolution') ? d['needs_resolution'] == true : (latestMay == false && latest?['resolution'] == null);

  /// Production capture locked by a "may NOT commence" (sync layer's prod_locked; derived when absent).
  bool get prodLocked => d.containsKey('prod_locked') ? d['prod_locked'] == true : (latestMay == false && !stale);

  /// Open Criticals: recorded and alerted; they lock nothing.
  List<Map<String, dynamic>> get holds => ((d['holds'] as List?) ?? const []).whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();

  /// Decisions of this phone not yet received by FSA while the server holds a stop.
  List<Map<String, dynamic>> get waiting => ((d['waiting'] as List?) ?? const []).whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();

  /// true = "Slaughter MAY commence", false = may NOT, null = no decision yet.
  bool? get latestMay {
    final l = latest;
    if (l == null) return null;
    final v = l['verdict'] ?? l['may'];
    if (v is bool) return v;
    return v == 'may';
  }

  bool get stale => d['decision_stale'] == true || latest?['stale'] == true;

  bool get closed {
    final c = d['closed'] ?? d['submitted'];
    if (c is bool) return c;
    return c != null;
  }

  String? get closedAt {
    final c = d['closed'];
    if (c is Map) return c['at']?.toString();
    return d['closed_at']?.toString();
  }

  String get otherIssues {
    final c = d['closed'];
    if (c is Map && c['other_issues'] != null) return c['other_issues'].toString();
    return (d['other_issues'] ?? '').toString();
  }

  List<Map<String, dynamic>> get ncs =>
      ((d['ncs'] ?? d['non_conformances']) as List?)?.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList() ?? const [];

  /// The keys of the values for one item, sorted by slot.
  List<int> slotsOf(String itemKey) {
    final out = <int>[];
    for (final k in values.keys) {
      final i = k.lastIndexOf('#');
      if (i > 0 && k.substring(0, i) == itemKey) {
        final n = int.tryParse(k.substring(i + 1));
        if (n != null && values[k] != null) out.add(n);
      }
    }
    out.sort();
    return out;
  }

  bool get started => values.values.any((v) => v != null);
}

/// The rule findings, looked up exactly: per item ("pre.ster", from evaluate) and per answer ("pre.ster#2", per-slot findings).
class Findings {
  final List<RuleFinding> all;
  final Map<String, List<RuleFinding>> _by = {};
  Findings(this.all) {
    for (final f in all) {
      _by.putIfAbsent(f.itemId, () => []).add(f);
    }
  }

  List<RuleFinding> of(String key) => _by[key] ?? const [];

  static const _rank = {'ok': 0, 'missing': 1, 'warn': 2, 'fail': 3};

  /// The worst level among the findings of these keys ('ok' when none but [answered]; 'missing' when none and not answered).
  String worst(Iterable<String> keys, {bool answered = false}) {
    String? w;
    for (final k in keys) {
      for (final f in of(k)) {
        if (w == null || (_rank[f.level] ?? 0) > (_rank[w] ?? 0)) w = f.level;
      }
    }
    return w ?? (answered ? 'ok' : 'none');
  }
}
