// Helpers for the on-device integration test (integration_test/app_test.dart). Live server, invented practice data.
import 'dart:async';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as rules;
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';

/// One run: the size label, the FlutterErrors collected per step, the step results, screenshots on the device.
class ItRun {
  final String size;
  final WidgetTester t;
  ItRun(this.size, this.t);

  String step = 'start';
  final List<String> errors = []; // "[step] text"
  final List<String> results = []; // "PASS step" / "FAIL step: why"
  final List<String> notes = [];
  final Set<String> snacks = {};
  int _shotNo = 0;
  Directory? _dir;
  FlutterExceptionHandler? _orig;

  void installErrorCollector() {
    _orig = FlutterError.onError;
    FlutterError.onError = (FlutterErrorDetails d) {
      final txt = d.exceptionAsString().split('\n').take(6).join(' | ');
      final ctx = d.context?.toDescription() ?? '';
      final lib = d.library ?? '';
      // The widget that caused it (RenderFlex overflow: the creator chain), short.
      final info = (d.informationCollector?.call() ?? const <DiagnosticsNode>[])
          .map((n) => n.toDescription())
          .where((s) => s.contains('creator') || s.contains('file:///') || s.contains('.dart'))
          .take(3)
          .join(' | ');
      final line = '[$size/$step] $lib $ctx: $txt ${info.isEmpty ? '' : '<< $info'}';
      errors.add(line);
      // ignore: avoid_print
      print('IT_FLUTTER_ERROR $line');
    };
  }

  void restoreErrorHandler() {
    if (_orig != null) FlutterError.onError = _orig;
  }

  int _errAtStepStart = 0;

  /// Runs one step; a failure is recorded (with the screen's texts) and rethrown when [critical].
  Future<bool> run(String name, Future<void> Function() body, {bool critical = true}) async {
    step = name;
    _errAtStepStart = errors.length;
    log('STEP $name');
    try {
      await body();
      await pumpFor(const Duration(milliseconds: 300));
      final newErr = errors.length - _errAtStepStart;
      results.add(newErr == 0 ? 'PASS $name' : 'FAIL $name: $newErr FlutterError(s)');
      log(results.last);
      return newErr == 0;
    } catch (e, st) {
      results.add('FAIL $name: ${e.toString().split('\n').take(4).join(' ')}');
      log(results.last);
      log(st.toString().split('\n').take(8).join('\n'));
      await dumpTexts();
      try {
        await shot('FAIL_$name');
      } catch (_) {}
      if (critical) rethrow;
      return false;
    }
  }

  void log(String s) {
    // ignore: avoid_print
    print('IT [$size] $s');
  }

  void note(String s) {
    notes.add(s);
    log('NOTE $s');
  }

  Future<Directory> dir() async {
    if (_dir != null) return _dir!;
    // App-private (app_flutter/it): the host reads it with `adb exec-out run-as <pkg> cat` (debug build).
    final Directory base = await getApplicationDocumentsDirectory();
    _dir = Directory('${base.path}/it');
    await _dir!.create(recursive: true);
    return _dir!;
  }

  /// A screenshot of the whole Flutter view (dialogs and sheets included), saved on the device as `<size>_<nn>_<name>.png`.
  Future<void> shot(String name) async {
    await pumpFor(const Duration(milliseconds: 250));
    _shotNo++;
    final safe = name.replaceAll(RegExp(r'[^A-Za-z0-9_-]+'), '_');
    final file = '${size}_${_shotNo.toString().padLeft(2, '0')}_$safe.png';
    try {
      final ro = t.binding.rootElement!.renderObject!;
      final layer = ro.debugLayer! as OffsetLayer;
      final img = await layer.toImage(ro.paintBounds);
      final bytes = await img.toByteData(format: ui.ImageByteFormat.png);
      img.dispose();
      final d = await dir();
      await File('${d.path}/$file').writeAsBytes(bytes!.buffer.asUint8List());
      log('SHOT $file');
    } catch (e) {
      log('SHOT FAILED $file: $e');
    }
  }

  /// Pumps frames for [d] of real time, noting any SnackBar text shown meanwhile.
  Future<void> pumpFor(Duration d) async {
    final end = DateTime.now().add(d);
    do {
      await t.pump(const Duration(milliseconds: 100));
      _readSnacks();
    } while (DateTime.now().isBefore(end));
  }

  void _readSnacks() {
    final f = find.descendant(of: find.byType(SnackBar), matching: find.byType(Text));
    for (final e in f.evaluate()) {
      final w = e.widget as Text;
      final s = w.data ?? w.textSpan?.toPlainText() ?? '';
      if (s.isNotEmpty && snacks.add(s)) log('SNACKBAR "$s"');
    }
  }

  /// Pumps until [f] finds something (or [timeout]).
  Future<void> waitFind(Finder f, {Duration timeout = const Duration(seconds: 30), String? what}) async {
    final end = DateTime.now().add(timeout);
    while (f.evaluate().isEmpty) {
      if (DateTime.now().isAfter(end)) throw TimeoutException('not shown after ${timeout.inSeconds} s: ${what ?? f.describeMatch(Plurality.one)}');
      await pumpFor(const Duration(milliseconds: 200));
    }
  }

  Future<void> waitGone(Finder f, {Duration timeout = const Duration(seconds: 30), String? what}) async {
    final end = DateTime.now().add(timeout);
    while (f.evaluate().isNotEmpty) {
      if (DateTime.now().isAfter(end)) throw TimeoutException('still shown after ${timeout.inSeconds} s: ${what ?? f.toString()}');
      await pumpFor(const Duration(milliseconds: 200));
    }
  }

  Future<void> waitUntil(FutureOr<bool> Function() cond, {Duration timeout = const Duration(seconds: 30), String? what}) async {
    final end = DateTime.now().add(timeout);
    while (!(await cond())) {
      if (DateTime.now().isAfter(end)) throw TimeoutException('waited ${timeout.inSeconds} s for ${what ?? 'a condition'}');
      await pumpFor(const Duration(milliseconds: 250));
    }
  }

  Future<void> tap(Finder f, {String? what}) async {
    await waitFind(f, timeout: const Duration(seconds: 15), what: what);
    final one = f.first;
    await t.ensureVisible(one);
    await pumpFor(const Duration(milliseconds: 150));
    await t.tap(one, warnIfMissed: true);
    await pumpFor(const Duration(milliseconds: 250));
  }

  Future<void> tapKey(String k) => tap(find.byKey(Key(k)), what: 'key $k');

  /// Types into a text field and leaves it (the app saves when a box is left).
  Future<void> type(Finder f, String text, {bool leave = true}) async {
    await waitFind(f, timeout: const Duration(seconds: 15));
    final one = f.first;
    await t.ensureVisible(one);
    await pumpFor(const Duration(milliseconds: 100));
    // As a person: tap the box, then type.
    await t.tap(one, warnIfMissed: true);
    await pumpFor(const Duration(milliseconds: 200));
    await t.enterText(one, text);
    await pumpFor(const Duration(milliseconds: 150));
    final ed = find.descendant(of: one, matching: find.byType(EditableText));
    if (ed.evaluate().isNotEmpty) {
      final st = t.state<EditableTextState>(ed.first);
      if (st.textEditingValue.text != text) {
        note('TYPE MISMATCH at $step: field shows "${st.textEditingValue.text}" after tap + typing "$text" '
            '(focus ${st.widget.focusNode.hasFocus})');
      }
    }
    if (leave) {
      FocusManager.instance.primaryFocus?.unfocus();
      await pumpFor(const Duration(milliseconds: 250));
    }
  }

  Future<void> typeKey(String k, String text, {bool leave = true}) => type(find.byKey(Key(k)), text, leave: leave);

  /// The text inside the sync chip.
  String chipText() {
    final f = find.descendant(of: find.byKey(const Key('sync-chip')), matching: find.byType(Text));
    return f.evaluate().map((e) => (e.widget as Text).data ?? '').join(' ');
  }

  String textsUnder(Finder f) => find
      .descendant(of: f, matching: find.byType(Text))
      .evaluate()
      .map((e) => (e.widget as Text).data ?? (e.widget as Text).textSpan?.toPlainText() ?? '')
      .where((s) => s.isNotEmpty)
      .join(' / ');

  Future<void> dumpTexts() async {
    final seen = <String>{};
    for (final e in find.byType(Text).evaluate()) {
      final w = e.widget as Text;
      final s = (w.data ?? w.textSpan?.toPlainText() ?? '').replaceAll('\n', ' ');
      if (s.isNotEmpty) seen.add(s);
      if (seen.length > 90) break;
    }
    log('SCREEN TEXTS: ${seen.join(' || ')}');
  }

  /// Fails when a FlutterError was collected since [since].
  void expectNoNewErrors(int since, String where) {
    final n = errors.length - since;
    expect(n, 0, reason: '$n FlutterError(s) at $where: ${errors.skip(since).join('\n')}');
  }

  Future<void> writeSummary() async {
    final lines = [
      'size=$size',
      ...results,
      for (final n in notes) 'NOTE $n',
      for (final s in snacks) 'SNACKBAR $s',
      for (final e in errors) 'ERROR $e',
    ];
    for (final l in lines) {
      // ignore: avoid_print
      print('IT_RESULT [$size] $l');
    }
    try {
      final d = await dir();
      await File('${d.path}/${size}_result.txt').writeAsString('${lines.join('\n')}\n');
    } catch (_) {}
  }
}

/// A sentence a person can read: no reason codes, no JSON, no HTTP numbers, no exception names.
List<String> plainProblems(String s) {
  final out = <String>[];
  if (s.trim().isEmpty) out.add('empty');
  if (RegExp(r'\b[a-z]+_[a-z_]+\b').hasMatch(s)) out.add('reason code');
  if (s.contains('{')) out.add('JSON');
  if (RegExp(r'\b(401|403|422|429|500)\b').hasMatch(s)) out.add('HTTP status');
  if (s.contains('Exception')) out.add('exception name');
  if (s.contains('null')) out.add('"null"');
  return out;
}

// ---------------------------------------------------------------- valid Morning answers from the form JSON (as test/e2e/helpers.dart)

List<Map> _items(Map form) => ((form['items'] as List?) ?? const []).whereType<Map>().toList();

String okYesNo(Map item) {
  for (final a in const ['yes', 'no']) {
    if (a != item['fail_value'] && a != item['problem_value']) return a;
  }
  return 'yes';
}

String okReading(Object? direction, Object? limit) {
  final l = limit is num ? limit : num.parse(limit.toString());
  final v = direction == 'min' ? l + 3 : (direction == 'max' ? l - 3 : l);
  final text = v is int || v == v.roundToDouble() ? v.round().toString() : v.toStringAsFixed(1);
  final (canon, err) = rules.parseReading(text);
  if (err != null) throw StateError('reading $text: $err');
  return canon!;
}

/// Every Morning item answered validly: `item_key#slot` -> answer object.
Map<String, Map<String, dynamic>> validMorningAnswers(Map form, int chillers, Map? settings) {
  final out = <String, Map<String, dynamic>>{};
  for (final it in _items(form)) {
    final k = it['item_key'].toString();
    if (it['part'] == 'production' || k.startsWith('prod.')) continue;
    final kind = it['kind'];
    final perChiller = it['group_key'] == 'per_chiller';
    final slots = perChiller ? [for (var n = 1; n <= chillers; n++) n] : [1];
    if (kind == 'yes_no') {
      for (final s in slots) {
        out['$k#$s'] = {'answer': okYesNo(it)};
      }
    } else if (kind == 'choice') {
      final opts = (it['options'] as List?) ?? const [];
      for (final s in slots) {
        out['$k#$s'] = {'answer': opts.contains('Fresh') ? 'Fresh' : opts.first.toString()};
      }
    } else if (kind == 'reading') {
      if (perChiller) {
        final lv = it['limit_variants'];
        for (final s in slots) {
          final lim = lv is Map ? (lv['limits'] as Map)['Fresh'] : it['limit_num'];
          out['$k#$s'] = {'value': okReading(it['direction'], lim)};
        }
      } else {
        final need = (settings != null && settings[k] != null) ? (settings[k] as num).toInt() : ((it['repeat_min'] as num?)?.toInt() ?? 1);
        for (var s = 1; s <= need; s++) {
          final v = okReading(it['direction'], it['limit_num']);
          out['$k#$s'] = it['number_required'] == true ? {'number': '$s', 'value': v} : {'value': v};
        }
      }
    } else if (kind == 'lot') {
      final fields = [for (final f in ((it['lot_fields'] as List?) ?? const [])) f.toString()];
      final lot = <String, dynamic>{'lot': 'IT-1', 'insp': '10', 'doa': '0', 'dip': '0', 'em': '0', 'fit': '10'};
      const extra = {'species': 'Bovine', 'species_other': '', 'permits': 'yes', 'procedures': 'yes', 'lk': '0', 'defects': '', 'action': ''};
      for (final f in fields) {
        lot[f] = extra[f] ?? '';
      }
      out['$k#1'] = lot;
    } else if (kind == 'notifiable') {
      out['$k#1'] = {'status': 'none', 'disease': ''};
    }
  }
  return out;
}

/// Every field of [want] is in [have] with the same text.
bool hasAll(dynamic have, Map want) {
  if (have is! Map) return false;
  for (final e in want.entries) {
    if ((have[e.key] ?? '').toString() != (e.value ?? '').toString()) return false;
  }
  return true;
}

Future<Map> valuesOf(ImiServices imi, String rid) async => ((await imi.day(rid)).data['values'] as Map?) ?? const {};

String saTag() {
  final sa = DateTime.now().toUtc().add(const Duration(hours: 2));
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(sa.hour)}${two(sa.minute)}${two(sa.second)}';
}
