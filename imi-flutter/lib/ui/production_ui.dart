// What the inspector picked or typed on the Production screen and has not saved yet (the open sub-tab, the line, the species, the
// drafts of a condemnation, the stopwatch, the typed samples, the detained draft, the vet's decision being entered). Kept on the
// DayController beside the record, so a background sync or a rebuild never jumps back or loses what is being typed.
import 'package:material_ui/material_ui.dart';

import '../rules/production_rules.dart';

class CondDraft {
  String condition = '';
  final number = TextEditingController();
  bool get started => condition.isNotEmpty || number.text.trim().isNotEmpty;
  void clear() {
    condition = '';
    number.clear();
  }
}

class OffalDraft {
  String item = '';
  String condition = '';
  final number = TextEditingController();
  bool get started => item.isNotEmpty || condition.isNotEmpty || number.text.trim().isNotEmpty;
  void clear() {
    item = '';
    condition = '';
    number.clear();
  }
}

/// The vet's decision on one detained carcass, while it is being entered.
class VetDraft {
  String? outcome;
  String? vetId;
  bool? paperSigned;
  final portion = TextEditingController();
}

class ProductionUi {
  /// 'counts' | 'sb' | 'det'
  String tab = 'counts';

  /// The line picked (line_no); null = the first line.
  int? line;

  /// Per line: the species the condemnations are entered for.
  final Map<int, String> species = {};

  final Map<String, CondDraft> _carcass = {};
  final Map<String, OffalDraft> _offal = {};
  final Map<int, TextEditingController> _checkValues = {};

  /// "Production complete" was tapped with something open: the open items are listed (and kept up to date).
  bool showIssues = false;

  // ---- stun-to-bleed and bleeding
  String? stunSpecies;
  String? bleedSpecies;
  final stunTyped = TextEditingController();
  final bleedTyped = TextEditingController();

  /// The stopwatch: started at [swStart] (microseconds of [nowMicros]); stopped at [swHundredths] (rounded UP to 0.01 s).
  int? swStart;
  int? swHundredths;

  /// The clock the stopwatch reads (a test may replace it).
  static int Function() nowMicros = () => DateTime.now().microsecondsSinceEpoch;

  bool get swRunning => swStart != null;

  /// Hundredths of a second since the start (not rounded up: only for the running display).
  int swElapsedNow() => swStart == null ? 0 : ((nowMicros() - swStart!) ~/ 10000).clamp(0, 1 << 31);

  void swStartNow() {
    swStart = nowMicros();
    swHundredths = null;
  }

  void swStop() {
    final s = swStart;
    if (s == null) return;
    swHundredths = ceilHundredths(nowMicros() - s);
    swStart = null;
  }

  void swClear() {
    swStart = null;
    swHundredths = null;
  }

  // ---- detained
  final detNo = TextEditingController();
  final detReason = TextEditingController();
  String? detSpecies;
  final Map<int, VetDraft> _vet = {};

  CondDraft carcass(int line, String species) => _carcass.putIfAbsent('$line|$species', CondDraft.new);
  OffalDraft offal(int line, String species) => _offal.putIfAbsent('$line|$species', OffalDraft.new);
  TextEditingController checkValue(int slot) => _checkValues.putIfAbsent(slot, TextEditingController.new);
  bool hasCheckValue(int slot) => _checkValues.containsKey(slot);
  VetDraft vet(int slot) => _vet.putIfAbsent(slot, VetDraft.new);
  void dropVet(int slot) => _vet.remove(slot)?.portion.dispose();

  /// The drafts typed and not added yet, as [draftKey]s (for the open issues).
  Set<String> get openDrafts => {
        for (final e in _carcass.entries)
          if (e.value.started) 'carcass|${e.key}',
        for (final e in _offal.entries)
          if (e.value.started) 'offal|${e.key}',
      };

  void dispose() {
    for (final d in _carcass.values) {
      d.number.dispose();
    }
    for (final d in _offal.values) {
      d.number.dispose();
    }
    for (final c in _checkValues.values) {
      c.dispose();
    }
    for (final v in _vet.values) {
      v.portion.dispose();
    }
    stunTyped.dispose();
    bleedTyped.dispose();
    detNo.dispose();
    detReason.dispose();
  }
}
