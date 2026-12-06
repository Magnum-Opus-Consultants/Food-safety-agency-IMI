// The form's items, rendered from the definition by kind (yes_no, choice, reading, lot, notifiable; anything else as a typed value).
// Answers are stored under "item_key#slot" with the web phone's value shapes: {answer} / {value} / {number, value} / {status, disease} / lot.
import 'package:material_ui/material_ui.dart';

import '../../rules/morning_rules.dart' as rules show parseReading;
import '../day_controller.dart';
import '../model.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../words.dart';
import '../../core/perf_counters.dart';

// ---------- item widgets kept between builds ----------
// A tap on one answer rebuilds the Morning screen; the cards of the OTHER items show exactly what they showed before. Each card is kept
// with a signature of everything it shows (its answers, its rule findings, the form, read-only, the day's number for it); while the
// signature is the same the SAME widget object is given again, and Flutter does not build it again. Theme and screen-size changes still
// rebuild them (those are their own dependencies).

final Expando<Map<String, (List<Object?>, Widget)>> _kept = Expando('kept item widgets');
final Expando<Map<String, Map<String, dynamic>>> _valuesByItem = Expando('values by item');
final Expando<Map<String, List<String>>> _findingsByItem = Expando('findings by item');

String _baseOf(String k) {
  final i = k.indexOf('#');
  return i < 0 ? k : k.substring(0, i);
}

/// The day's answers grouped by item key ("pre.ster" -> {"pre.ster#1": ..., "pre.ster#2": ...}), once per record.
Map<String, Map<String, dynamic>> _valuesIndex(DayView v) => _valuesByItem[v] ??= () {
      final out = <String, Map<String, dynamic>>{};
      for (final e in v.values.entries) {
        (out[_baseOf(e.key)] ??= <String, dynamic>{})[e.key] = e.value;
      }
      return out;
    }();

/// The rule findings grouped by item key, as "id|level|message", once per evaluation.
Map<String, List<String>> _findingsIndex(Findings f) => _findingsByItem[f] ??= () {
      final out = <String, List<String>>{};
      for (final x in f.all) {
        (out[_baseOf(x.itemId)] ??= <String>[]).add('${x.itemId}|${x.level}|${x.message}');
      }
      return out;
    }();

/// [make]'s widget, or the one made before when [sig] is the same as then.
Widget keptWidget(DayController ctl, String id, List<Object?> sig, Widget Function() make) {
  final cache = _kept[ctl] ??= {};
  final hit = cache[id];
  if (hit != null && DayController.deepSame(hit.$1, sig)) return hit.$2;
  final w = make();
  cache[id] = (sig, w);
  return w;
}

/// Everything an item card (not per chiller) shows: its answers in every slot, its findings, the day's number for it.
List<Object?> itemSignature(DayController ctl, FormItem item) => [
      ctl.form, item, ctl.closed, ctl.settings[item.key], ctl.shownRows[item.key],
      _valuesIndex(ctl.view)[item.key] ?? const {},
      _findingsIndex(ctl.findings)[item.key] ?? const [],
    ];

/// Everything chiller [n]'s card shows: each per-chiller item's answer and findings for that chiller (and the Fresh/Frozen pick).
List<Object?> chillerSignature(DayController ctl, List<FormItem> items, int n) {
  final values = _valuesIndex(ctl.view), found = _findingsIndex(ctl.findings);
  final sig = <Object?>[ctl.form, ctl.closed, n];
  for (final it in items) {
    final k = '${it.key}#$n';
    sig
      ..add(it)
      ..add(values[it.key]?[k])
      ..add([for (final f in found[it.key] ?? const <String>[]) if (f.startsWith('$k|')) f]);
    final by = it.limitVariants?['by_item'];
    if (by != null) sig.add(values[_baseOf('$by#$n')]?['$by#$n']);
  }
  return sig;
}

/// Everything one section shows: per-chiller groups, then each item; "All OK" for the section's yes/no questions.
class SectionView extends StatelessWidget {
  final DayController ctl;
  final FormSection section;
  const SectionView({super.key, required this.ctl, required this.section});

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.SectionView'));
    final ro = ctl.closed;
    final perChiller = section.items.where((i) => i.perChiller).toList();
    final others = section.items.where((i) => !i.perChiller).toList();
    final okable = others.where((i) => i.kind == 'yes_no' && i.okAnswer != null).toList();
    final unanswered = okable.where((i) => ctl.view.value('${i.key}#1') == null).toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      // "Mark all OK" only while something is unanswered.
      if (okable.length >= 2 && !ro && unanswered.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: MidButton(
            'Mark all OK (${unanswered.length} left)',
            key: Key('all-ok-${section.name}'),
            icon: Icons.done_all,
            expand: true,
            onPressed: () async {
                    for (final i in unanswered) {
                      if (!context.mounted) return;
                      // Only a question STILL unanswered (a sync or another tap may have answered it meanwhile).
                      if (ctl.view.value('${i.key}#1') != null) continue;
                      await ctl.setAnswer(context, '${i.key}#1', {'answer': i.okAnswer});
                    }
                  },
          ),
        ),
      if (okable.length >= 2 && !ro && unanswered.isNotEmpty)
        const Padding(
          padding: EdgeInsets.only(bottom: 12),
          child: Small('Fills in Yes or No only. Readings are never filled in for you.'),
        ),
      if (perChiller.isNotEmpty)
        LayoutBuilder(builder: (context, box) {
          final cards = [
            for (var n = 1; n <= ctl.view.chillers; n++)
              keptWidget(ctl, 'chiller#$n', chillerSignature(ctl, perChiller, n), () => ChillerCard(ctl: ctl, items: perChiller, n: n)),
          ];
          // Two chillers per row when the pane has the room (about 340 each); one per row on a phone.
          if (box.maxWidth < 640 * context.textScale.clamp(1.0, 1.3) || cards.length < 2) {
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: cards);
          }
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            for (var i = 0; i < cards.length; i += 2)
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Expanded(child: cards[i]),
                const SizedBox(width: 12),
                Expanded(child: i + 1 < cards.length ? cards[i + 1] : const SizedBox.shrink()),
              ]),
          ]);
        }),
      for (final it in others) keptWidget(ctl, 'item:${it.key}', itemSignature(ctl, it), () => ItemView(ctl: ctl, item: it)),
    ]);
  }
}

/// A question card as the mock-up's ".q": a thin line, rounded; a red or amber tint and border when the item is not in order.
class FindingCard extends StatelessWidget {
  final String level;
  final Widget child;
  final Key? cardKey;
  const FindingCard({super.key, required this.level, required this.child, this.cardKey});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final quiet = level == 'none' || level == 'missing';
    final mark = levelLine(context, level);
    return Container(
      key: cardKey,
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 14),
      decoration: BoxDecoration(
        color: level == 'fail' ? c.noSoft : (level == 'warn' ? c.warnSoft : c.surface),
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: Border.all(color: quiet || level == 'ok' ? c.line : mark, width: quiet || level == 'ok' ? 1 : 2),
      ),
      child: child,
    );
  }
}

class FindingLines extends StatelessWidget {
  final List<String> keys;
  final DayController ctl;

  /// Lines that something else on the card already says (e.g. the notifiable-disease notice).
  final bool Function(String message)? hide;
  const FindingLines({super.key, required this.keys, required this.ctl, this.hide});

  /// A "missing" message that only repeats a question already on screen ("Facility clean?", "Chiller 1: clean?",
  /// "answer the 4 questions") is not shown again; one that says what to do ("name the disease") is.
  bool _repeatsQuestion(String m) {
    final t = m.trim().toLowerCase();
    if (t.startsWith('answer the ')) return true;
    final form = ctl.form;
    if (form == null) return false;
    return (_labelNorms[form] ??= {for (final i in form.items) _norm(i.label)}).contains(_norm(m));
  }

  static final RegExp _chillerPrefix = RegExp(r'^chiller( \d+)?: ');
  static String _norm(String x) => x.toLowerCase().replaceAll(_chillerPrefix, '').replaceAll('?', '').trim();

  /// The form's question labels, normalised as [_norm] does, once per form.
  static final Expando<Set<String>> _labelNorms = Expando('label norms');

  @override
  Widget build(BuildContext context) {
    final lines = <Widget>[];
    final seen = <String>{};
    for (final k in keys) {
      for (final f in ctl.findings.of(k)) {
        if (f.level == 'ok' || f.message.isEmpty || !seen.add(f.message)) continue;
        if (f.level == 'missing' && _repeatsQuestion(f.message)) continue;
        if (hide?.call(f.message) ?? false) continue;
        // Still needed (e.g. a lot's action taken, which holds back MAY) in amber, as "check this", not small grey.
        final (fg, _) = levelColors(context, f.level == 'missing' ? 'warn' : f.level);
        lines.add(Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Text(displayLine(f.message), style: TextStyle(color: fg, fontWeight: FontWeight.w600, fontSize: minText)),
        ));
      }
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: lines);
  }
}

Map<String, dynamic>? _map(dynamic v) => v is Map ? v.cast<String, dynamic>() : null;

class ItemHeader extends StatelessWidget {
  final FormItem item;
  final String? title;
  final double gap;
  const ItemHeader({super.key, required this.item, this.title, this.gap = 10});
  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(title ?? displayLabel(item.label), style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: context.c.ink)),
      if (item.raw['help'] != null || item.raw['help_text'] != null)
        Padding(padding: const EdgeInsets.only(top: 2), child: Small((item.raw['help'] ?? item.raw['help_text']).toString())),
      if (gap > 0) SizedBox(height: gap),
    ]);
  }
}

/// One item that is not per chiller.
class ItemView extends StatelessWidget {
  final DayController ctl;
  final FormItem item;
  const ItemView({super.key, required this.ctl, required this.item});

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.item'));
    switch (item.kind) {
      case 'yes_no':
        return _yesNo(context);
      case 'choice':
        return _choice(context);
      case 'reading':
        return ReadingRows(ctl: ctl, item: item);
      case 'lot':
        return LotList(ctl: ctl, item: item);
      case 'notifiable':
        return NotifiableView(ctl: ctl, item: item);
      default:
        return _typed(context);
    }
  }

  String _level(String k) => ctl.findings.worst([k, item.key], answered: ctl.view.value(k) != null);

  Widget _yesNo(BuildContext context) {
    final k = '${item.key}#1';
    final a = _map(ctl.view.value(k))?['answer']?.toString();
    return FindingCard(
      cardKey: Key('item-${item.key}'),
      level: _level(k),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        QuestionRow(
          question: ItemHeader(item: item, gap: 0),
          control: YesNo(
            keyPrefix: 'yn-${item.key}',
            value: a,
            badValue: item.failValue ?? item.problemValue,
            onPick: ctl.closed ? null : (x) => ctl.setAnswer(context, k, {'answer': x}),
          ),
        ),
        if (item.photoIfNo && a == 'no') const Padding(padding: EdgeInsets.only(top: 8), child: Small('Photo wanted (photos come in a later version).')),
        FindingLines(keys: [k], ctl: ctl),
      ]),
    );
  }

  Widget _choice(BuildContext context) {
    final k = '${item.key}#1';
    final a = _map(ctl.view.value(k))?['answer']?.toString();
    return FindingCard(
      cardKey: Key('item-${item.key}'),
      level: _level(k),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ItemHeader(item: item),
        PickChips(
          keyPrefix: 'ch-${item.key}',
          options: item.options,
          selected: a,
          onPick: ctl.closed ? null : (x) => ctl.setAnswer(context, k, {'answer': x}),
        ),
        FindingLines(keys: [k], ctl: ctl),
      ]),
    );
  }

  Widget _typed(BuildContext context) {
    final k = '${item.key}#1';
    final cur = _map(ctl.view.value(k))?['value']?.toString() ?? '';
    return FindingCard(
      cardKey: Key('item-${item.key}'),
      level: _level(k),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ItemHeader(item: item),
        _ReadingBox(
          label: item.unit.isEmpty ? displayLabel(item.label) : '${displayLabel(item.label)} (${item.unit})',
          fieldKey: Key('typed-${item.key}'),
          initial: cur,
          enabled: !ctl.closed,
          result: null,
          boxWidth: 320,
          onSave: (v) => ctl.setAnswer(context, k, v.trim().isEmpty ? null : {'value': v.trim()}),
        ),
        FindingLines(keys: [k], ctl: ctl),
      ]),
    );
  }
}

/// One chiller: every per-chiller item for chiller n (clean, empty, Fresh/Frozen, product temperature with its variant limit).
class ChillerCard extends StatelessWidget {
  final DayController ctl;
  final List<FormItem> items;
  final int n;
  const ChillerCard({super.key, required this.ctl, required this.items, required this.n});

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.item'));
    final keys = items.map((i) => '${i.key}#$n').toList();
    final answered = keys.every((k) => ctl.view.value(k) != null);
    final level = ctl.findings.worst(keys, answered: answered);
    return FindingCard(
      cardKey: Key('chiller-$n'),
      level: level,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('Chiller $n', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: context.c.ink)),
        for (final it in items) Padding(padding: const EdgeInsets.only(top: 10), child: _question(context, it)),
        FindingLines(keys: keys, ctl: ctl),
      ]),
    );
  }

  /// One per-chiller question: its words and its control on one row when the card has the room (the temperature under its words).
  Widget _question(BuildContext context, FormItem it) {
    final ro = ctl.closed;
    final q = Text(displayLabel(it.label, inChiller: true), style: TextStyle(fontWeight: FontWeight.w600, color: context.c.ink));
    final k = '${it.key}#$n';
    if (it.kind == 'yes_no') {
      return QuestionRow(
        question: q,
        controlWidth: 200,
        sideBySideFrom: 300,
        gap: 6,
        control: YesNo(
          keyPrefix: 'ch$n-${it.key}',
          value: _map(ctl.view.value(k))?['answer']?.toString(),
          badValue: it.failValue,
          onPick: ro ? null : (x) => ctl.setAnswer(context, k, {'answer': x}),
        ),
      );
    }
    if (it.kind == 'choice') {
      return QuestionRow(
        question: q,
        controlWidth: 200,
        sideBySideFrom: 300,
        gap: 6,
        control: PickChips(
          keyPrefix: 'ch$n-${it.key}',
          options: it.options,
          selected: _map(ctl.view.value(k))?['answer']?.toString(),
          onPick: ro ? null : (x) => ctl.setAnswer(context, k, {'answer': x}),
        ),
      );
    }
    if (it.kind == 'reading') {
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [q, const SizedBox(height: 2), _temp(context, it)]);
    }
    return q;
  }

  Widget _temp(BuildContext context, FormItem it) {
    final k = '${it.key}#$n';
    final raw = _map(ctl.view.value(k))?['value']?.toString();
    final lv = it.limitVariants;
    dynamic lim = it.limit;
    String? pick;
    if (lv != null) {
      pick = _map(ctl.view.value('${lv['by_item']}#$n'))?['answer']?.toString();
      lim = pick == null ? null : (lv['limits'] as Map?)?[pick];
    }
    final res = (raw ?? '').trim().isEmpty
        ? null
        : (lv != null && pick == null)
            ? (ok: false, text: 'Pick ${((lv['limits'] as Map?)?.keys ?? const []).join(' or ')} first')
            : lim == null
                ? null
                : readingText(raw, it.direction, lim, it.unit);
    return _ReadingBox(
      label: 'Temperature${it.unit.isNotEmpty ? ' (${it.unit})' : ''}',
      fieldKey: Key('ch$n-temp'),
      initial: raw ?? '',
      enabled: !ctl.closed,
      result: res,
      boxWidth: ImiSize.numberBox,
      onSave: (v) => ctl.setAnswer(context, k, v.trim().isEmpty ? null : {'value': v.trim()}),
    );
  }
}

/// The rules' (R1, parseReading) refusal of a typed reading, as a line under the box; null = it may be saved (blank clears it).
String? readingRefusal(String typed) {
  if (typed.trim().isEmpty) return null;
  final err = rules.parseReading(typed).$2;
  if (err == 'too_many_decimals') return 'At most 2 decimals: NOT saved. Type it again.';
  if (err != null) return 'Not a number: NOT saved. Type it again.';
  return null;
}

/// A reading box: saves on leaving; a reading the rules refuse (not a number, more than 2 decimals) is NOT saved and says so.
class _ReadingBox extends StatefulWidget {
  final String label;
  final String initial;
  final bool enabled;
  final ({bool ok, String text})? result;
  final ValueChanged<String> onSave;
  final Key? fieldKey;
  final int max;
  final bool numeric;

  /// The box's width (grows with the text size); the result goes beside it when there is room, under it otherwise.
  /// Null = the full width, the result under it.
  final double? boxWidth;
  const _ReadingBox(
      {required this.label,
      required this.initial,
      required this.enabled,
      required this.result,
      required this.onSave,
      this.fieldKey,
      this.max = Limits.value,
      this.numeric = true,
      this.boxWidth});
  @override
  State<_ReadingBox> createState() => _ReadingBoxState();
}

class _ReadingBoxState extends State<_ReadingBox> {
  String? _err;
  // The box keeps its own text and focus, so the "−" key beside it can change the sign and put the cursor back without saving a
  // half-typed value: the reading is saved when the box is left, as when typing (tester, 29 Nov 2026: the phone's number keypad has
  // no minus, and frozen chillers read minus 12 °C or colder).
  late final TextEditingController _ctl = TextEditingController(text: widget.initial);
  final FocusNode _focus = FocusNode();

  @override
  void didUpdateWidget(_ReadingBox old) {
    super.didUpdateWidget(old);
    if (widget.initial != old.initial && !_focus.hasFocus && _ctl.text != widget.initial) _ctl.text = widget.initial;
  }

  @override
  void dispose() {
    _ctl.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _toggleMinus() {
    final t = _ctl.text.trim();
    final negative = t.startsWith('-') || t.startsWith('−');
    final next = negative ? t.substring(1) : '-$t';
    _ctl.value = TextEditingValue(text: next, selection: TextSelection.collapsed(offset: next.length));
    if (!_focus.hasFocus) _focus.requestFocus();
  }

  Widget _minusKey(BuildContext context) {
    final c = context.c;
    final fk = widget.fieldKey;
    final on = widget.enabled;
    // Inside the field's tap region: tapping it does not count as leaving the field (nothing is saved half-typed).
    return TextFieldTapRegion(
      child: Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Tooltip(
          message: 'Minus: make the number negative (or positive again)',
          child: SizedBox(
            width: ImiSize.touch,
            height: 56,
            child: Material(
              color: c.chip,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius), side: BorderSide(color: c.line, width: 2)),
              child: InkWell(
                key: fk is ValueKey<String> ? Key('${fk.value}-minus') : null,
                canRequestFocus: false,
                borderRadius: BorderRadius.circular(ImiSize.radius),
                onTap: on ? _toggleMinus : null,
                child: Center(
                  child: Text('−',
                      semanticsLabel: 'Minus',
                      style: TextStyle(fontSize: 28, fontWeight: FontWeight.w800, height: 1, color: on ? c.ink : c.muted)),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final input = LimitedField(
        fieldKey: widget.fieldKey,
        label: widget.label,
        initial: widget.initial,
        controller: _ctl,
        focusNode: _focus,
        max: widget.max,
        enabled: widget.enabled,
        keyboard: widget.numeric ? const TextInputType.numberWithOptions(decimal: true, signed: true) : TextInputType.text,
        errorText: _err,
        onSave: (v) {
          final refusal = widget.numeric ? readingRefusal(v) : null;
          if (refusal != null) {
            setState(() => _err = refusal);
            return;
          }
          if (_err != null) setState(() => _err = null);
          widget.onSave(v);
        },
      );
    // A reading (a number) has the minus key beside it; "its number" (text) does not.
    final field = widget.numeric
        ? Row(crossAxisAlignment: CrossAxisAlignment.start, children: [Expanded(child: input), const SizedBox(width: 8), _minusKey(context)])
        : input;
    final r = widget.result;
    final result = r == null
        ? null
        : Text(r.text, style: TextStyle(color: r.ok ? c.yes : c.no, fontWeight: FontWeight.w600, fontSize: minText));
    final bw = widget.boxWidth;
    if (bw == null) return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [field, ?result]);
    final w = (bw + (widget.numeric ? ImiSize.touch + 8 : 0)) * context.textScale.clamp(1.0, 1.3);
    return LayoutBuilder(builder: (context, box) {
      if (box.maxWidth < w + 120) {
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [field, ?result]);
      }
      return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(width: w, child: field),
        if (result != null) ...[const SizedBox(width: 12), Expanded(child: Padding(padding: const EdgeInsets.only(top: 22), child: result))],
      ]);
    });
  }
}

const String _incomplete = 'Needs the number and the reading';

/// Sterilizer / hand-wash rows: "its number" + "reading", at least the day's number of rows, "Add a reading" up to repeat_max.
class ReadingRows extends StatelessWidget {
  final DayController ctl;
  final FormItem item;
  const ReadingRows({super.key, required this.ctl, required this.item});

  @override
  Widget build(BuildContext context) {
    final v = ctl.view;
    final slots = v.slotsOf(item.key);
    final need = (ctl.settings[item.key] as num?)?.toInt() ?? item.repeatMin;
    var n = need;
    for (final s in slots) {
      if (s > n) n = s;
    }
    final shown = ctl.shownRows[item.key] ?? 0; // rows added and not typed in yet (not sent)
    if (shown > n) n = shown;
    if (n > item.repeatMax && item.repeatMax > 0) n = item.repeatMax;
    if (item.repeatMax <= 1) n = 1;
    final name = displayLabel(item.label).replaceFirst(RegExp(r' reading$'), '');
    final keys = [item.key, for (var s = 1; s <= n; s++) '${item.key}#$s'];
    final dirWord = item.direction == 'max' ? 'or below' : 'or more';
    return FindingCard(
      cardKey: Key('rows-${item.key}'),
      level: ctl.findings.worst(keys, answered: slots.length >= need),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(
          item.repeatMax > 1
              ? '$name readings'
              : displayLabel(item.label),
          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: context.c.ink),
        ),
        Small(item.repeatMax > 1
            ? '${numText(item.limit)} ${item.unit} $dirWord. At least $need readings.'
            : '${numText(item.limit)} ${item.unit} $dirWord.'),
        for (var s = 1; s <= n; s++) _row(context, s, name),
        if (n < item.repeatMax && !ctl.closed)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: MidButton('Add a reading', key: Key('${item.key}-add'), icon: Icons.add,
                // An empty row is shown, not sent: an accidental tap changes nothing (it was saved empty and put a MAY out of date).
                onPressed: () => ctl.showAnotherRow(item.key, n + 1)),
          ),
        FindingLines(keys: [item.key], ctl: ctl),
      ]),
    );
  }

  Widget _row(BuildContext context, int s, String name) {
    final k = '${item.key}#$s';
    final cur = _map(ctl.view.value(k)) ?? const {};
    final number = (cur['number'] ?? '').toString();
    final value = (cur['value'] ?? '').toString();
    void save(String field, String x) {
      final next = {'number': number, 'value': value, field: x.trim()};
      if (!item.numberRequired) next.remove('number');
      final empty = next.values.every((e) => e.toString().trim().isEmpty);
      ctl.setAnswer(context, k, empty ? null : next);
    }

    final res = value.trim().isNotEmpty && (number.trim().isNotEmpty || !item.numberRequired)
        ? readingText(value, item.direction, item.limit, item.unit)
        : (value.isNotEmpty || number.isNotEmpty)
            ? (ok: false, text: _incomplete)
            : null;
    final numBox = _ReadingBox(
      label: 'Its number',
      fieldKey: Key('$k-no'),
      initial: number,
      enabled: !ctl.closed,
      result: null,
      max: Limits.number,
      numeric: false,
      onSave: (x) => save('number', x),
    );
    final valBox = _ReadingBox(
      label: 'Reading${item.unit.isNotEmpty ? ' (${item.unit})' : ''}',
      fieldKey: Key('$k-t'),
      initial: value,
      enabled: !ctl.closed,
      result: null,
      onSave: (x) => save('value', x),
    );
    final c = context.c;
    final ts = context.textScale.clamp(1.0, 1.3);
    final title = Text('$name $s', style: TextStyle(fontWeight: FontWeight.w700, color: c.ink));
    final result = res == null
        ? null
        // A reading half typed in (the number, not yet the reading) is not wrong: plain, not red.
        : Text(res.text, style: TextStyle(color: res.ok ? c.yes : (res.text == _incomplete ? c.muted : c.no), fontWeight: FontWeight.w600, fontSize: minText));
    // One compact row per reading, from the card's own width: [name][its number][reading][result]; on a phone the name above
    // and the result under the two boxes; stacked only when very narrow.
    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        LayoutBuilder(builder: (context, box) {
          final w = box.maxWidth;
          final nw = 130 * ts, vw = 150 * ts, tw = 116 * ts;
          if (w >= tw + nw + vw + 140 * ts) {
            return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(width: tw, child: Padding(padding: const EdgeInsets.only(top: 22), child: title)),
              if (item.numberRequired) ...[SizedBox(width: nw, child: numBox), const SizedBox(width: 10)],
              SizedBox(width: vw, child: valBox),
              const SizedBox(width: 12),
              Expanded(child: Padding(padding: const EdgeInsets.only(top: 22), child: result ?? const SizedBox.shrink())),
            ]);
          }
          if (w >= 280 * ts) {
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Padding(padding: const EdgeInsets.only(top: 4), child: title),
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                if (item.numberRequired) ...[Expanded(child: numBox), const SizedBox(width: 10)],
                Expanded(child: valBox),
              ]),
              ?result,
            ]);
          }
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Padding(padding: const EdgeInsets.only(top: 4), child: title),
            if (item.numberRequired) numBox,
            valBox,
            ?result,
          ]);
        }),
        FindingLines(keys: [k], ctl: ctl),
      ]),
    );
  }
}

/// Ante-mortem lots: base boxes plus the form's lot_fields; every change resends the whole lot.
class LotList extends StatelessWidget {
  final DayController ctl;
  final FormItem item;
  const LotList({super.key, required this.ctl, required this.item});

  Map<String, dynamic> _blank(int s) => {
        'lot': 'Lot $s',
        'insp': '',
        'doa': '',
        'dip': '',
        'em': '',
        'fit': '',
        for (final f in item.lotFields) f: '',
      };

  @override
  Widget build(BuildContext context) {
    final slots = ctl.view.slotsOf(item.key);
    final lots = slots.isEmpty ? [1] : slots;
    final maxLots = item.repeatMax;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text('Ante-mortem lots', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: context.c.ink)),
      ),
      const Padding(padding: EdgeInsets.only(bottom: 8), child: Small('One card per lot or range. Add a lot for each group of animals.')),
      for (final s in lots) _lot(context, s, lots.length),
      if (!ctl.closed && lots.length < maxLots)
        MidButton('Add a lot', key: const Key('lot-add'), icon: Icons.add, onPressed: () {
          var n = 0;
          for (final s in lots) {
            if (s > n) n = s;
          }
          ctl.setAnswer(context, '${item.key}#${n + 1}', _blank(n + 1));
        }),
      const SizedBox(height: 10),
    ]);
  }

  Widget _lot(BuildContext context, int s, int count) {
    final k = '${item.key}#$s';
    final lot = {..._blank(s), ...?_map(ctl.view.value(k))};
    final lf = item.lotFields;
    final ro = ctl.closed;
    void save(String f, dynamic v) => ctl.setAnswer(context, k, {...lot, f: v});
    final numFields = [
      ['insp', 'Number inspected'],
      ['doa', 'Dead on arrival'],
      ['dip', 'Dead in pen'],
      ['em', 'Emergency slaughter'],
      if (lf.contains('lk')) ['lk', 'Last kill'],
      ['fit', 'Number fit for slaughter'],
    ];
    Widget box(String f, String l, {int max = Limits.lot, bool numeric = true, bool multi = false}) => LimitedField(
          fieldKey: Key('lot-$f-$s'),
          label: l,
          initial: (lot[f] ?? '').toString(),
          max: max,
          enabled: !ro,
          multiline: multi,
          keyboard: numeric ? TextInputType.number : null,
          onSave: (v) => save(f, v.trim()),
        );
    return FindingCard(
      cardKey: Key('lot-$s'),
      level: ctl.findings.worst([k], answered: ctl.view.value(k) != null),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        box('lot', lf.isNotEmpty ? 'Lot / range number' : 'Lot', numeric: false),
        if (lf.contains('species')) ...[
          const Padding(padding: EdgeInsets.only(top: 6, bottom: 6), child: Text('Species', style: TextStyle(fontWeight: FontWeight.w600))),
          PickChips(
            keyPrefix: 'lot-sp-$s',
            options: item.speciesOptions,
            selected: lot['species']?.toString(),
            onPick: ro ? null : (o) => save('species', o),
          ),
          if (lf.contains('species_other') && lot['species'] == 'Other')
            box('species_other', 'Which species? (Other)', max: Limits.lotSpeciesOther, numeric: false),
        ],
        LayoutBuilder(builder: (context, b) {
          // The counts side by side (about 200 each) when the card has the room; one per line on a narrow phone.
          final ts = context.textScale.clamp(1.0, 1.3);
          final w = b.maxWidth >= 420 * ts ? 200 * ts : b.maxWidth;
          return Wrap(spacing: 10, children: [for (final f in numFields) SizedBox(width: w, child: box(f[0], f[1]))]);
        }),
        if (lf.contains('permits'))
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: QuestionRow(
              question: const Text('Permits / removal certificates present?'),
              control: YesNo(keyPrefix: 'lot-permits-$s', value: lot['permits']?.toString(), onPick: ro ? null : (x) => save('permits', x)),
            ),
          ),
        if (lf.contains('procedures'))
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: QuestionRow(
              question: const Text('Ante-mortem procedures followed correctly?'),
              control: YesNo(
                  keyPrefix: 'lot-procedures-$s', value: lot['procedures']?.toString(), onPick: ro ? null : (x) => save('procedures', x)),
            ),
          ),
        if (lf.contains('defects')) ...[
          box('defects', 'Description of defects', max: Limits.lotDefects, numeric: false, multi: true),
          const Small('C, T and F branded animals: note them in this description, with the letter and the number.'),
        ],
        if (lf.contains('action')) box('action', 'Action taken', max: Limits.lotAction, numeric: false, multi: true),
        FindingLines(keys: [k], ctl: ctl),
        if (count > 1 && !ro)
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
              onPressed: () => ctl.setAnswer(context, k, null),
              icon: const Icon(Icons.delete_outline),
              label: const Text('Remove this lot'),
            ),
          ),
      ]),
    );
  }
}

/// Notifiable disease: none / suspected / confirmed, the disease name (list or "Other"), and the alert line.
class NotifiableView extends StatefulWidget {
  final DayController ctl;
  final FormItem item;
  const NotifiableView({super.key, required this.ctl, required this.item});
  @override
  State<NotifiableView> createState() => _NotifiableViewState();
}

class _NotifiableViewState extends State<NotifiableView> {
  String _other = '';

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    final item = widget.item;
    final k = '${item.key}#1';
    final nv = _map(ctl.view.value(k)) ?? const {};
    final status = nv['status']?.toString();
    final disease = (nv['disease'] ?? '').toString();
    final raised = status == 'suspected' || status == 'confirmed';
    final ro = ctl.closed;
    final opts = item.options.where((o) => !(raised && o == 'none')).toList();
    final c = context.c;
    return FindingCard(
      cardKey: Key('item-${item.key}'),
      level: ctl.findings.worst([k, item.key], answered: status != null),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ItemHeader(item: item, title: 'Notifiable disease'),
        PickChips(
          keyPrefix: 'notif',
          options: opts,
          selected: status,
          labelOf: (o) => o == 'none' ? 'None' : o[0].toUpperCase() + o.substring(1),
          colorOf: (o) => o == 'none' ? c.yes : c.no,
          onPick: ro ? null : (o) => ctl.setAnswer(context, k, {'status': o, 'disease': o == 'none' ? '' : disease}),
        ),
        if (raised) ...[
          if (item.raw['disease_list_note'] != null)
            Padding(padding: const EdgeInsets.only(top: 8), child: Small('The names below are ${item.raw['disease_list_note']}.')),
          const SizedBox(height: 8),
          PickChips(
            keyPrefix: 'disease',
            options: item.diseaseList.where((x) => x != 'Other').toList(),
            selected: disease,
            onPick: ro ? null : (d) => ctl.setAnswer(context, k, {'status': status, 'disease': d}),
          ),
          // A typed name only when the form's list offers "Other" (forms v1/v2 do; an official list without "Other" is picked from the
          // menu, never typed).
          if (!ro && item.diseaseList.contains('Other')) ...[
            LimitedField(label: 'Other disease: type the name', max: Limits.disease, onChanged: (v) => setState(() => _other = v)),
            Align(
              alignment: Alignment.centerLeft,
              child: MidButton('Use this name',
                  onPressed: _other.trim().isEmpty ? null : () => ctl.setAnswer(context, k, {'status': status, 'disease': _other.trim()})),
            ),
          ],
          Notice(NoticeKind.stop,
              text: 'Notifiable disease: ${status == 'confirmed' ? 'confirmed' : 'suspected'} ${disease.isEmpty ? '(name it)' : disease}. '
                  'The regional managers and the IMI manager are alerted.'),
        ],
        FindingLines(
            keys: [k],
            ctl: ctl,
            hide: raised && disease.isNotEmpty ? (m) => m.toLowerCase().startsWith('notifiable disease') : null),
      ]),
    );
  }
}
