// The three Production sub-tabs of Louis's design (renderCounts, sbTab, detTab), drawn from the production definition (species, lists,
// limits, checks) and the abattoir's set-up (tier, lines). Every capture control is off while Production is read-only (a closed day, or
// "may NOT commence"); looking (the line, the species, the tabs) and "Raise non-conformance" stay open, and so does the vet's decision
// on a detained carcass (R30: the vet's lines always flow in).
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../rules/production_rules.dart';
import '../day_controller.dart';
import '../model.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../words.dart';
import 'nc_sheet.dart';

/// The design's precision note (one rule for every typed reading).
const precNote =
    'Readings: a whole number or up to 2 decimals (for example 7.25). More decimals are refused, so a reading is never rounded to the other side of a limit.';
const precBad = 'Use at most 2 decimals (for example 7.25)';

/// The vet's outcomes (ledger/vet.py VET_OUTCOMES and OUTCOME_LABELS), in the design's order (DET_DECISIONS).
const vetOutcomes = {
  'passed': 'Passed',
  'partially_condemned': 'Partially condemned',
  'condemned': 'Condemned',
  'conditionally_passed_freezing': 'Conditionally passed subject to freezing',
};

Widget _title(BuildContext context, String t, {Key? key}) =>
    Text(t, key: key, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: context.c.ink));

Widget _label(BuildContext context, String t) => Padding(
      padding: const EdgeInsets.only(top: 12, bottom: 6),
      child: Text(t, style: TextStyle(fontWeight: FontWeight.w600, color: context.c.ink, fontSize: minText)),
    );

/// The species the samples and the detained list offer: those of the abattoir's lines (definition order), else the definition's.
List<String> sampleSpecies(DayController ctl) {
  final def = ctl.prodDef!;
  final onLines = {for (final l in ctl.prodSetup.lines) ...l.species};
  final out = [for (final s in def.species) if (onLines.isEmpty || onLines.contains(s.code)) s.code];
  return out.isEmpty ? [for (final s in def.species) s.code] : out;
}

/// The species picked for a sample list: the one picked if it is offered, else the first with a head count today, else the first.
String pickedSpecies(DayController ctl, String? picked, List<String> offered) {
  if (picked != null && offered.contains(picked)) return picked;
  final def = ctl.prodDef!;
  for (final sp in offered) {
    for (final l in ctl.prodSetup.lines) {
      if (ctl.prod.head(def, l.lineNo, sp) > 0) return sp;
    }
  }
  return offered.first;
}

/// A line of text with its buttons: side by side when there is room, the buttons under the text otherwise.
class _ItemRow extends StatelessWidget {
  final Widget text;
  final List<Widget> buttons;
  const _ItemRow({super.key, required this.text, required this.buttons});
  @override
  Widget build(BuildContext context) {
    final ts = context.textScale.clamp(1.0, 1.5);
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: BoxDecoration(border: Border(bottom: BorderSide(color: context.c.line))),
      child: LayoutBuilder(builder: (context, box) {
        if (box.maxWidth >= 560 * ts) {
          return Row(children: [Expanded(child: text), const SizedBox(width: 8), Wrap(spacing: 8, children: buttons)]);
        }
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          text,
          if (buttons.isNotEmpty) ...[const SizedBox(height: 6), Wrap(spacing: 8, runSpacing: 8, children: buttons)],
        ]);
      }),
    );
  }
}

/// A searchable pick-list (the design's picker): type to filter, tap to pick; "All n" opens the whole list; Enter picks the first
/// match. When something is picked it shows the choice with "Change".
class SearchPick extends StatefulWidget {
  final List<String> options;
  final String value;
  final ValueChanged<String>? onPick;
  final String hint;
  final String keyPrefix;
  const SearchPick({super.key, required this.options, required this.value, required this.onPick, required this.hint, required this.keyPrefix});
  @override
  State<SearchPick> createState() => _SearchPickState();
}

class _SearchPickState extends State<SearchPick> {
  final _q = TextEditingController();
  bool _all = false;

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  void _pick(String v) {
    _q.clear();
    _all = false;
    widget.onPick?.call(v);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final k = widget.keyPrefix;
    if (widget.value.isNotEmpty) {
      return Row(children: [
        Expanded(child: Text(widget.value, key: Key('$k-value'), style: TextStyle(fontWeight: FontWeight.w700, color: c.ink, fontSize: 16))),
        const SizedBox(width: 8),
        MidButton('Change', key: Key('$k-change'), onPressed: widget.onPick == null ? null : () => setState(() {
              _all = true;
              widget.onPick!('');
            })),
      ]);
    }
    final q = _q.text.trim().toLowerCase();
    final all = widget.options;
    final m = q.isEmpty ? all : [for (final x in all) if (x.toLowerCase().contains(q)) x];
    final open = q.isNotEmpty || _all || all.length <= 3;
    final shown = q.isNotEmpty ? m.take(12).toList() : m;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Row(crossAxisAlignment: CrossAxisAlignment.center, children: [
        Expanded(
          child: TextField(
            key: Key('$k-search'),
            controller: _q,
            enabled: widget.onPick != null,
            onChanged: (_) => setState(() {}),
            onSubmitted: (_) {
              if (m.isNotEmpty) _pick(m.first);
            },
            onTapOutside: (_) => FocusManager.instance.primaryFocus?.unfocus(),
            style: const TextStyle(fontSize: 16),
            decoration: InputDecoration(hintText: widget.hint, prefixIcon: const Icon(Icons.search)),
          ),
        ),
        if (all.length > 3) ...[
          const SizedBox(width: 8),
          MidButton(_all ? 'Hide' : 'All ${all.length}',
              key: Key('$k-all'), onPressed: widget.onPick == null ? null : () => setState(() => _all = !_all)),
        ],
      ]),
      if (open)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: m.isEmpty
              ? Small('No match for "${_q.text.trim()}". Check the spelling or clear the search.', key: Key('$k-none'))
              : Wrap(spacing: 8, runSpacing: 8, children: [
                  for (final x in shown)
                    ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: ImiSize.mid),
                      child: OutlinedButton(
                        key: Key('$k-opt-$x'),
                        onPressed: widget.onPick == null ? null : () => setState(() => _pick(x)),
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size(ImiSize.mid, ImiSize.mid),
                          padding: const EdgeInsets.symmetric(horizontal: 14),
                          backgroundColor: c.chip,
                          foregroundColor: c.ink,
                          side: BorderSide(color: c.line, width: 2),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(99)),
                          textStyle: const TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w500),
                        ),
                        child: Text(x, textAlign: TextAlign.center),
                      ),
                    ),
                  if (m.length > shown.length) Small('${m.length - shown.length} more: keep typing'),
                ]),
        ),
    ]);
  }
}

/// A number box that saves when it is left (as the Morning's readings); [check] says why a typed value is refused (then nothing is
/// saved and the box says so), null = it may be saved.
class _SaveBox extends StatefulWidget {
  final String label;
  final String initial;
  final bool enabled;
  final Key? fieldKey;
  final String? Function(String typed) check;
  final ValueChanged<String> onSave;
  const _SaveBox(
      {required this.label,
      required this.initial,
      required this.enabled,
      required this.check,
      required this.onSave,
      this.fieldKey});
  @override
  State<_SaveBox> createState() => _SaveBoxState();
}

class _SaveBoxState extends State<_SaveBox> {
  String? _err;
  @override
  Widget build(BuildContext context) => LimitedField(
        fieldKey: widget.fieldKey,
        label: widget.label,
        initial: widget.initial,
        max: Limits.value,
        enabled: widget.enabled,
        keyboard: TextInputType.number,
        errorText: _err,
        onSave: (v) {
          final e = widget.check(v);
          setState(() => _err = e);
          if (e == null) widget.onSave(v);
        },
      );
}

String? _headRefusal(String v) {
  if (isBlank(v)) return null;
  final n = parseWhole(v);
  if (n == null) return 'Whole number, 0 or more: NOT saved.';
  if (n > maxHead) return 'At most $maxHead: NOT saved.';
  return null;
}

// ================================================================ Counts

class ProdCounts extends StatelessWidget {
  final DayController ctl;
  const ProdCounts({super.key, required this.ctl});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final setup = ctl.prodSetup;
    final ui = ctl.prodUi;
    final c = context.c;
    final sched = def.speciesGroup == 'poultry' ? 'Schedule 9 · poultry' : 'Schedule 8 · red meat';
    final tierName = const {'low': 'Low', 'medium': 'Medium', 'high': 'High'}[setup.tier] ?? setup.tier;
    final header = Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Text.rich(
        TextSpan(children: [
          TextSpan(text: sched, style: const TextStyle(fontWeight: FontWeight.w700)),
          TextSpan(text: ' · $tierName tier · kept separately per line and species'),
        ]),
        key: const Key('counts-sched'),
        style: TextStyle(color: c.muted, fontSize: minText),
      ),
    );
    if (setup.lines.isEmpty) {
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        header,
        const Notice(NoticeKind.warn,
            key: Key('no-lines'),
            text: 'No slaughter line is set up for this abattoir yet. The regional manager sets the lines; they come to this device with signal.'),
      ]);
    }
    final line = setup.line(ui.line ?? -1) ?? setup.lines.first;
    final n = line.lineNo;
    final species = [for (final s in line.species) if (def.speciesIndex(s) > 0) s];
    final picked = ui.species[n];
    final cur = species.isEmpty ? null : (picked != null && species.contains(picked) ? picked : species.first);
    final e = ctl.prod;
    bool has(String sp) =>
        e.head(def, n, sp) > 0 ||
        e.carcassRows(line: n, species: sp).isNotEmpty ||
        e.offalRows(line: n, species: sp).isNotEmpty ||
        e.noneCarcass(n, sp) != null ||
        e.noneOffal(n, sp) != null ||
        ui.carcass(n, sp).started ||
        ui.offal(n, sp).started;
    final others = [
      for (final l in setup.lines)
        if (l.lineNo != n && lineHasEvidence(def, l, e)) l.name
    ];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      header,
      if (setup.lines.length < 2)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text.rich(TextSpan(children: [const TextSpan(text: 'Line: '), TextSpan(text: line.name, style: const TextStyle(fontWeight: FontWeight.w700))]),
              key: const Key('one-line'), style: TextStyle(color: c.ink)),
        )
      else ...[
        _label(context, 'Which slaughter line?'),
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: PickChips(
            keyPrefix: 'line',
            options: [for (final l in setup.lines) '${l.lineNo}'],
            selected: '$n',
            labelOf: (o) => setup.lineName(int.parse(o)),
            onPick: (o) {
              ui.line = int.parse(o);
              ctl.prodChanged();
            },
          ),
        ),
      ],
      ImiCard(
        key: const Key('slaughtered'),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _title(context, '${setup.tier == 'low' ? 'Slaughtered today' : 'Slaughtered this shift'} · ${line.name}'),
          const Small('Head per species; units are worked out per species and in total.'),
          for (final sp in species) _HeadRow(ctl: ctl, line: n, species: sp),
          if (species.isEmpty) const Small('No species of the production list is set up on this line.'),
        ]),
      ),
      if (cur != null) ...[
        Padding(
          padding: const EdgeInsets.only(top: 12, bottom: 6),
          child: Text.rich(
            TextSpan(children: [
              const TextSpan(text: 'Condemnations for (one species at a time; '),
              WidgetSpan(alignment: PlaceholderAlignment.middle, child: _Dot(color: c.brand)),
              const TextSpan(text: ' = has entries)'),
            ]),
            style: TextStyle(fontWeight: FontWeight.w600, color: c.ink, fontSize: minText),
          ),
        ),
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: Wrap(spacing: 8, runSpacing: 8, children: [
            for (final sp in species)
              _SpeciesChip(
                key: Key('chip-$sp'),
                label: def.shortName(sp),
                on: sp == cur,
                dot: has(sp),
                onTap: () {
                  ui.species[n] = sp;
                  ctl.prodChanged();
                },
              ),
          ]),
        ),
        _CarcassCard(ctl: ctl, line: n, species: cur, sched: sched),
        _OffalCard(ctl: ctl, line: n, species: cur, sched: sched),
      ],
      if (setup.tier == 'low') _PostMortem(ctl: ctl, line: line) else _Checks(ctl: ctl, line: line),
      if (cur != null) _Live(ctl: ctl, line: line, species: cur),
      if (others.isNotEmpty) Small('Also recorded today: ${others.join(', ')}', key: const Key('also-recorded')),
    ]);
  }
}

/// The design's "●" (a species with entries), drawn as a dot (the phone's fonts need not have the character).
class _Dot extends StatelessWidget {
  final Color color;
  const _Dot({required this.color});
  @override
  Widget build(BuildContext context) => Icon(Icons.circle, size: 10, color: color, semanticLabel: 'has entries');
}

/// A species chip as PickChips' round pick button, with the dot when the species has entries. The text keeps an invisible "●" (as
/// TickLabel keeps its "✓") so screen readers and finders read it.
class _SpeciesChip extends StatelessWidget {
  final String label;
  final bool on;
  final bool dot;
  final VoidCallback onTap;
  const _SpeciesChip({super.key, required this.label, required this.on, required this.dot, required this.onTap});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    const hidden = TextStyle(fontSize: 0.01, color: Color(0x00000000));
    return ConstrainedBox(
      constraints: const BoxConstraints(minHeight: ImiSize.mid),
      child: OutlinedButton(
        onPressed: onTap,
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(ImiSize.mid, ImiSize.mid),
          padding: const EdgeInsets.symmetric(horizontal: 14),
          backgroundColor: on ? c.brandSoft : c.chip,
          foregroundColor: on ? c.brand : c.ink,
          side: BorderSide(color: on ? c.brand : c.line, width: 2),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(99)),
          textStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: on ? FontWeight.w700 : FontWeight.w500),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (on) const Icon(Icons.check, size: 18),
          Flexible(
            child: Text.rich(TextSpan(children: [
              if (on) const TextSpan(text: '✓', style: hidden),
              TextSpan(text: on ? ' $label' : label),
              if (dot) const TextSpan(text: ' ●', style: hidden),
            ])),
          ),
          if (dot) ...[const SizedBox(width: 6), _Dot(color: c.brand)],
        ]),
      ),
    );
  }
}

class _HeadRow extends StatelessWidget {
  final DayController ctl;
  final int line;
  final String species;
  const _HeadRow({required this.ctl, required this.line, required this.species});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final e = ctl.prod;
    final sp = def.speciesOf(species)!;
    final slot = countSlot(line, def.speciesIndex(species));
    final c = context.c;
    final label = Text.rich(
      TextSpan(children: [
        TextSpan(text: sp.label, style: TextStyle(fontWeight: FontWeight.w600, color: c.ink)),
        if (sp.unitHint.isNotEmpty) TextSpan(text: ' (${sp.unitHint})', style: TextStyle(color: c.muted, fontSize: minText)),
      ]),
    );
    final box = _SaveBox(
      fieldKey: Key('head-$species'),
      label: 'Head',
      initial: e.hasHead(def, line, species) ? '${e.head(def, line, species)}' : '',
      enabled: !ctl.prodReadOnly,
      check: _headRefusal,
      onSave: (v) {
        if (isBlank(v)) {
          if (e.hasHead(def, line, species)) ctl.setProd(context, kCount, slot, null);
          return;
        }
        ctl.setProd(context, kCount, slot, {'line': line, 'species': species, 'head': parseWhole(v)});
      },
    );
    final ts = context.textScale.clamp(1.0, 1.5);
    return Padding(
      padding: const EdgeInsets.only(top: 4),
      child: LayoutBuilder(builder: (context, b) {
        if (b.maxWidth >= 330 * ts) {
          return Row(children: [Expanded(child: label), const SizedBox(width: 12), SizedBox(width: 140 * ts, child: box)]);
        }
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [Padding(padding: const EdgeInsets.only(top: 6), child: label), box]);
      }),
    );
  }
}

/// "Add ..." with "Clear" beside it when a draft was started.
Widget _addRow(BuildContext context, {required Widget add, Widget? clear}) => Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Row(children: [Expanded(child: add), if (clear != null) ...[const SizedBox(width: 10), clear]]),
    );

class _CarcassCard extends StatelessWidget {
  final DayController ctl;
  final int line;
  final String species;
  final String sched;
  const _CarcassCard({required this.ctl, required this.line, required this.species, required this.sched});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final e = ctl.prod;
    final ro = ctl.prodReadOnly;
    final c = context.c;
    final rows = e.carcassRows(line: line, species: species);
    final none = e.noneCarcass(line, species);
    final draft = ctl.prodUi.carcass(line, species);
    final typed = draft.number.text;
    final number = parseWhole(typed);
    final numErr = isBlank(typed) ? null : (number == null || number < 1 ? 'Whole number, 1 or more' : (number > maxHead ? 'At most $maxHead' : null));
    final ready = draft.condition.isNotEmpty && number != null && numErr == null;
    final head = e.head(def, line, species);
    final cn = e.carcasses(line, species);
    final short = def.shortName(species);

    Future<void> add() async {
      final slot = nextFreeRow(ctl.prod, kCarcass);
      if (slot == 0) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('No more rows: at most 500 carcass entries a day.')));
        return;
      }
      final ok = await ctl.setProd(context, kCarcass, slot, {'line': line, 'species': species, 'condition': draft.condition, 'number': number});
      if (!ok) return;
      final n0 = ctl.prod.noneCarcass(line, species);
      if (n0 != null && context.mounted) await ctl.setProd(context, kCarcass, n0.slot, null); // "none" no longer holds
      draft.clear();
      ctl.prodChanged();
    }

    return ImiCard(
      key: const Key('carcass'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, 'Whole carcasses condemned · $short'),
        for (final r in rows)
          _ItemRow(
            key: Key('carcass-item-${r.slot}'),
            text: Text('${r.number} × ${r.data['condition']}', style: TextStyle(color: c.ink, fontWeight: FontWeight.w600)),
            buttons: [MidButton('Remove', key: Key('carc-del-${r.slot}'), onPressed: ro ? null : () => ctl.setProd(context, kCarcass, r.slot, null))],
          ),
        if (rows.isEmpty) ...[
          const Padding(padding: EdgeInsets.only(top: 4), child: Small('None yet.')),
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: MidButton(
              none != null ? 'No carcasses condemned today: recorded (tap to undo)' : 'No carcasses condemned today',
              key: const Key('no-carc'),
              icon: none != null ? Icons.check : null,
              color: none != null ? c.yes : null,
              onPressed: ro
                  ? null
                  : () => none != null
                      ? ctl.setProd(context, kCarcass, none.slot, null)
                      : ctl.setProd(context, kCarcass, nextFreeRow(ctl.prod, kCarcass), {'line': line, 'species': species, 'none': true}),
            ),
          ),
        ],
        if (cn > 0 && head == 0)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text('Condemnations recorded but no ${short.toLowerCase()} slaughtered.',
                key: const Key('carc-flag'), style: TextStyle(color: c.no, fontWeight: FontWeight.w700)),
          )
        else if (condemnedMoreThanSlaughtered(head, cn))
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text('More whole carcasses condemned ($cn) than slaughtered ($head).',
                key: const Key('carc-flag'), style: TextStyle(color: c.no, fontWeight: FontWeight.w700)),
          ),
        _label(context, 'Condition (${def.conditionsSource})'),
        SearchPick(
          keyPrefix: 'carc-cond',
          options: def.conditions,
          value: draft.condition,
          hint: 'Type to search, e.g. cyst',
          onPick: ro
              ? null
              : (v) {
                  draft.condition = v;
                  ctl.prodChanged();
                },
        ),
        const SizedBox(height: 6),
        LimitedField(
          fieldKey: const Key('carc-n'),
          label: 'Number of carcasses',
          controller: draft.number,
          max: Limits.number,
          enabled: !ro,
          keyboard: TextInputType.number,
          errorText: numErr,
          onChanged: (_) => ctl.prodChanged(),
        ),
        _addRow(context,
            add: MidButton('Add carcasses', key: const Key('carc-add'), icon: Icons.add, fill: true, onPressed: ready && !ro ? add : null),
            clear: draft.started && !ro
                ? MidButton('Clear', key: const Key('carc-clear'), onPressed: () {
                    draft.clear();
                    ctl.prodChanged();
                  })
                : null),
      ]),
    );
  }
}

class _OffalCard extends StatelessWidget {
  final DayController ctl;
  final int line;
  final String species;
  final String sched;
  const _OffalCard({required this.ctl, required this.line, required this.species, required this.sched});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final e = ctl.prod;
    final ro = ctl.prodReadOnly;
    final c = context.c;
    final rows = e.offalRows(line: line, species: species);
    final none = e.noneOffal(line, species);
    final draft = ctl.prodUi.offal(line, species);
    final typed = draft.number.text;
    final number = parseWhole(typed);
    final numErr = isBlank(typed) ? null : (number == null || number < 1 ? 'Whole number, 1 or more' : (number > maxHead ? 'At most $maxHead' : null));
    final ready = draft.item.isNotEmpty && draft.condition.isNotEmpty && number != null && numErr == null;
    final short = def.shortName(species);

    Future<void> add() async {
      final slot = nextFreeRow(ctl.prod, kOffal);
      if (slot == 0) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('No more rows: at most 500 offal entries a day.')));
        return;
      }
      final ok = await ctl.setProd(
          context, kOffal, slot, {'line': line, 'species': species, 'item': draft.item, 'condition': draft.condition, 'number': number});
      if (!ok) return;
      final n0 = ctl.prod.noneOffal(line, species);
      if (n0 != null && context.mounted) await ctl.setProd(context, kOffal, n0.slot, null);
      draft.clear();
      ctl.prodChanged();
    }

    return ImiCard(
      key: const Key('offal'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, 'Offal condemned · $short'),
        for (final r in rows)
          _ItemRow(
            key: Key('offal-item-${r.slot}'),
            text: Text('${r.number} × ${r.data['item']} · ${r.data['condition']}', style: TextStyle(color: c.ink, fontWeight: FontWeight.w600)),
            buttons: [MidButton('Remove', key: Key('off-del-${r.slot}'), onPressed: ro ? null : () => ctl.setProd(context, kOffal, r.slot, null))],
          ),
        if (rows.isEmpty) ...[
          const Padding(padding: EdgeInsets.only(top: 4), child: Small('None yet.')),
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: MidButton(
              none != null ? 'No offal condemned today: recorded (tap to undo)' : 'No offal condemned today',
              key: const Key('no-off'),
              icon: none != null ? Icons.check : null,
              color: none != null ? c.yes : null,
              onPressed: ro
                  ? null
                  : () => none != null
                      ? ctl.setProd(context, kOffal, none.slot, null)
                      : ctl.setProd(context, kOffal, nextFreeRow(ctl.prod, kOffal), {'line': line, 'species': species, 'none': true}),
            ),
          ),
        ],
        _label(context, 'Offal item (${sched.split(' · ').first} offal columns)'),
        SearchPick(
          keyPrefix: 'off-item',
          options: def.offalItems,
          value: draft.item,
          hint: 'Search offal item…',
          onPick: ro
              ? null
              : (v) {
                  draft.item = v;
                  ctl.prodChanged();
                },
        ),
        _label(context, 'Condition (same list as carcasses)'),
        SearchPick(
          keyPrefix: 'off-cond',
          options: def.conditions,
          value: draft.condition,
          hint: 'Type to search, e.g. cyst',
          onPick: ro
              ? null
              : (v) {
                  draft.condition = v;
                  ctl.prodChanged();
                },
        ),
        const SizedBox(height: 6),
        LimitedField(
          fieldKey: const Key('off-n'),
          label: 'How many',
          controller: draft.number,
          max: Limits.number,
          enabled: !ro,
          keyboard: TextInputType.number,
          errorText: numErr,
          onChanged: (_) => ctl.prodChanged(),
        ),
        _addRow(context,
            add: MidButton('Add offal', key: const Key('off-add'), icon: Icons.add, fill: true, onPressed: ready && !ro ? add : null),
            clear: draft.started && !ro
                ? MidButton('Clear', key: const Key('off-clear'), onPressed: () {
                    draft.clear();
                    ctl.prodChanged();
                  })
                : null),
      ]),
    );
  }
}

class _PostMortem extends StatelessWidget {
  final DayController ctl;
  final ProdLine line;
  const _PostMortem({required this.ctl, required this.line});
  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final n = line.lineNo;
    return ImiCard(
      key: const Key('pm-done'),
      child: QuestionRow(
        question: Text(def.postMortemQuestion, style: TextStyle(fontWeight: FontWeight.w600, color: context.c.ink)),
        control: YesNo(
          keyPrefix: 'pm-done',
          value: ctl.prod.postMortem(n),
          badValue: 'no',
          onPick: ctl.prodReadOnly ? null : (v) => ctl.setProd(context, kPostMortem, n, {'line': n, 'answer': v}),
        ),
      ),
    );
  }
}

class _Checks extends StatelessWidget {
  final DayController ctl;
  final ProdLine line;
  const _Checks({required this.ctl, required this.line});
  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final tier = ctl.prodSetup.tier;
    final checks = def.checksFor(tier);
    return ImiCard(
      key: const Key('checks'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, '${tier == 'medium' ? 'Checks · twice a shift' : 'Scheduled checks · one tap each'} · ${line.name}'),
        for (var i = 0; i < checks.length; i++) _CheckRow(ctl: ctl, line: line.lineNo, index: i + 1, check: checks[i]),
        if (checks.isEmpty) const Small('No scheduled checks are set for this tier.'),
        const Padding(padding: EdgeInsets.only(top: 8), child: Small('Not-due checks remind you later. You can still answer them now.')),
      ]),
    );
  }
}

class _CheckRow extends StatefulWidget {
  final DayController ctl;
  final int line;
  final int index;
  final ProdCheck check;
  const _CheckRow({required this.ctl, required this.line, required this.index, required this.check});
  @override
  State<_CheckRow> createState() => _CheckRowState();
}

class _CheckRowState extends State<_CheckRow> {
  String? _err;

  int get _slot => checkSlot(widget.line, widget.index);

  TextEditingController get _value {
    final ui = widget.ctl.prodUi;
    if (ui.hasCheckValue(_slot)) return ui.checkValue(_slot);
    final v = widget.ctl.prod.check(widget.line, widget.index)?['value'];
    return ui.checkValue(_slot)..text = v is num ? fmtNum(v) : '';
  }

  /// The typed reading as a number (null = blank); false = refused (said under the box).
  (bool, num?) _typed() {
    final t = _value.text;
    if (isBlank(t)) return (true, null);
    final p = parseDecimal(t);
    if (p.error != null) {
      setState(() => _err = p.error == 'too_many_decimals' ? precBad : 'Not a number: NOT saved.');
      return (false, null);
    }
    if (_err != null) setState(() => _err = null);
    return (true, p.value);
  }

  void _send(String ok) {
    final (good, value) = _typed();
    if (!good) return;
    widget.ctl.setProd(context, kCheck, _slot, {'line': widget.line, 'check': widget.check.id, 'ok': ok, 'value': value});
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    final c = context.c;
    final ck = widget.check;
    final ans = ctl.prod.check(widget.line, widget.index);
    final ok = ans?['ok']?.toString();
    final due = checkDue(ck, ctl.clock());
    final ro = ctl.prodReadOnly;
    final when = ctl.prodSetup.tier == 'medium' && ctl.view.shift.isNotEmpty ? '${ctl.view.shift} · ${ck.when}' : ck.when;
    return Container(
      key: Key('check-${ck.id}'),
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: due && ok == null ? c.warnSoft : c.surface,
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: Border.all(color: due && ok == null ? c.warnLine : c.line),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
          Text(ck.name, style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
          if (due && ok == null) const LevelBadge('warn', text: 'Due'),
        ]),
        Small(when),
        if (ck.unit.isNotEmpty)
          LimitedField(
            fieldKey: Key('check-${ck.id}-value'),
            label: 'Reading (${ck.unit})',
            controller: _value,
            max: Limits.value,
            enabled: !ro,
            keyboard: const TextInputType.numberWithOptions(decimal: true, signed: true),
            errorText: _err,
            onSave: (_) {
              if (ok != null) _send(ok); // a reading changed after OK / Not OK was tapped is sent again
            },
          ),
        const SizedBox(height: 4),
        YesNo(keyPrefix: 'check-${ck.id}', yesLabel: 'OK', noLabel: 'Not OK', value: ok, badValue: 'no', onPick: ro ? null : _send),
      ]),
    );
  }
}

class _Live extends StatelessWidget {
  final DayController ctl;
  final ProdLine line;
  final String species;
  const _Live({required this.ctl, required this.line, required this.species});
  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final e = ctl.prod;
    final n = line.lineNo;
    final heads = {for (final sp in line.species) if (def.speciesIndex(sp) > 0) sp: e.head(def, n, sp)};
    final ct = e.carcassRows(line: n).fold(0, (a, r) => a + r.number);
    final ot = e.offalRows(line: n).fold(0, (a, r) => a + r.number);
    final where = ctl.prodSetup.tier == 'medium' ? 'This shift on this line' : 'This line';
    return Notice(NoticeKind.live,
        key: const Key('live'),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('$where: ${countText(def, heads)} · carcasses condemned $ct · offal $ot'),
          Text(
              '${def.shortName(species)}: slaughtered ${oneCount(def, species, e.head(def, n, species))} · carcasses ${e.carcasses(n, species)} · '
              'offal ${e.offal(n, species)}',
              key: const Key('live-species'),
              style: const TextStyle(fontWeight: FontWeight.w400)),
        ]));
  }
}

// ================================================================ Stun and bleed

class ProdStunBleed extends StatefulWidget {
  final DayController ctl;
  const ProdStunBleed({super.key, required this.ctl});
  @override
  State<ProdStunBleed> createState() => _ProdStunBleedState();
}

class _ProdStunBleedState extends State<ProdStunBleed> {
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    _syncTicker();
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  /// The running time is shown every 0.1 s while the stopwatch runs; nothing ticks otherwise.
  void _syncTicker() {
    final run = widget.ctl.prodUi.swRunning;
    if (run && _tick == null) _tick = Timer.periodic(const Duration(milliseconds: 100), (_) => setState(() {}));
    if (!run) {
      _tick?.cancel();
      _tick = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    final def = ctl.prodDef!;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      _stun(context),
      _bleed(context),
      if (def.samplingNote.isNotEmpty) Notice(NoticeKind.note, key: const Key('sampling-note'), text: def.samplingNote),
    ]);
  }

  Widget _speciesChips(String prefix, List<String> offered, String cur, ValueChanged<String> pick) {
    final def = widget.ctl.prodDef!;
    if (offered.length < 2) return Small(def.shortName(cur));
    return PickChips(keyPrefix: prefix, options: offered, selected: cur, labelOf: def.shortName, onPick: pick);
  }

  /// The stun-to-bleed value to add: the stopwatch's (rounded up) when it was stopped, else the typed seconds. (value, source, refusal)
  (num?, String, String?) _stunValue() {
    final ui = widget.ctl.prodUi;
    if (ui.swHundredths != null) {
      final h = ui.swHundredths!;
      if (h <= 0) return (null, 'timer', 'The timer shows 0 seconds: time again, or type the seconds.');
      final s = secondsOf(h);
      if (s > maxStunSeconds) return (null, 'timer', 'The timer ran over ${fmtNum(maxStunSeconds)} seconds: clear it and time again, or type the seconds.');
      return (s, 'timer', null);
    }
    final t = ui.stunTyped.text;
    if (isBlank(t)) return (null, 'typed', null);
    final p = parseDecimal(t);
    if (p.error == 'too_many_decimals') return (null, 'typed', precBad);
    if (p.value == null || p.value! <= 0) return (null, 'typed', 'Type the seconds as a number above 0');
    if (p.value! > maxStunSeconds) return (null, 'typed', 'At most ${fmtNum(maxStunSeconds)} seconds');
    return (p.value, 'typed', null);
  }

  Widget _stun(BuildContext context) {
    final ctl = widget.ctl;
    final def = ctl.prodDef!;
    final ui = ctl.prodUi;
    final ro = ctl.prodReadOnly;
    final c = context.c;
    final offered = sampleSpecies(ctl);
    final sel = pickedSpecies(ctl, ui.stunSpecies, offered);
    final lim = def.stunMax;
    final (value, source, refusal) = _stunValue();
    final samples = ctl.prod.rows(kStun);
    final timeText = ui.swRunning ? fmtSec(ui.swElapsedNow() / 100) : (ui.swHundredths != null ? fmtSec(secondsOf(ui.swHundredths!)) : '0,00 s');
    final typedRes = ui.swHundredths == null && value != null
        ? (lim != null && stunOver(value, def)
            ? Text('${fmtSec(value)}: OVER the limit of ${fmtNum(lim)} s', style: TextStyle(color: c.no, fontWeight: FontWeight.w700))
            : Text('${fmtSec(value)}${lim != null ? ': within ${fmtNum(lim)} s' : ''}', style: TextStyle(color: c.yes, fontWeight: FontWeight.w700)))
        : null;

    Future<void> add() async {
      final v = value;
      if (v == null) return;
      final slot = nextFreeRow(ctl.prod, kStun);
      if (slot == 0) return;
      final ok = await ctl.setProd(context, kStun, slot, {'species': sel, 'seconds': v, 'source': source});
      if (!ok) return;
      ui.swClear();
      ui.stunTyped.clear();
      _syncTicker();
      ctl.prodChanged();
    }

    return ImiCard(
      key: const Key('sb-card'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, 'Stun-to-bleed time (a timed sample)'),
        if (lim != null) Small('From the stun to the bleeding cut: ${fmtNum(lim)} seconds at most (${def.stunRegulation}).'),
        const SizedBox(height: 6),
        _speciesChips('sbsel', offered, sel, (s) {
          ui.stunSpecies = s;
          ctl.prodChanged();
        }),
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Text(timeText,
              key: const Key('sw-time'),
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 40, fontWeight: FontWeight.w800, color: ui.swRunning ? c.brand : c.ink, fontFeatures: const [FontFeature.tabularFigures()])),
        ),
        Row(children: [
          Expanded(
            child: ui.swRunning
                ? BigButton('Stop', key: const Key('sw-stop'), expand: true, kind: BtnKind.danger, onPressed: () {
                    ui.swStop();
                    _syncTicker();
                    ctl.prodChanged();
                  })
                : BigButton('Start the timer', key: const Key('sw-start'), expand: true, onPressed: ro
                    ? null
                    : () {
                        ui.swStartNow();
                        _syncTicker();
                        ctl.prodChanged();
                      }),
          ),
          if (ui.swHundredths != null) ...[
            const SizedBox(width: 10),
            MidButton('Clear', key: const Key('sw-clear'), onPressed: () {
              ui.swClear();
              _syncTicker();
              ctl.prodChanged();
            }),
          ],
        ]),
        if (ui.swHundredths != null && refusal != null)
          Padding(padding: const EdgeInsets.only(top: 6), child: Text(refusal, style: TextStyle(color: c.no, fontWeight: FontWeight.w700))),
        if (ui.swHundredths != null && value != null && lim != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(stunOver(value, def) ? '${fmtSec(value)}: OVER the limit of ${fmtNum(lim)} s' : '${fmtSec(value)}: within ${fmtNum(lim)} s',
                key: const Key('sw-res'), style: TextStyle(color: stunOver(value, def) ? c.no : c.yes, fontWeight: FontWeight.w700)),
          ),
        _label(context, 'Or type the seconds (timed by hand)'),
        const Small('$precNote The stopwatch time is rounded UP to 0.01 s.', key: Key('prec-note-sb')),
        _typedRow(context,
            field: LimitedField(
              fieldKey: const Key('sb-typed'),
              label: 'Seconds',
              controller: ui.stunTyped,
              max: Limits.value,
              enabled: !ro && ui.swHundredths == null,
              keyboard: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => ctl.prodChanged(),
            ),
            result: ui.swHundredths == null && refusal != null
                ? Text(refusal, key: const Key('sb-typed-res'), style: TextStyle(color: c.no, fontWeight: FontWeight.w700))
                : (typedRes == null ? null : KeyedSubtree(key: const Key('sb-typed-res'), child: typedRes))),
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: MidButton('Add this sample', key: const Key('sb-add'), icon: Icons.add, fill: true, onPressed: value != null && !ro ? add : null),
        ),
        const SizedBox(height: 6),
        Column(key: const Key('sb-list'), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (final r in samples) _stunRow(context, r),
          if (samples.isEmpty) const Small('No samples yet.'),
        ]),
      ]),
    );
  }

  Widget _stunRow(BuildContext context, ProdRow r) {
    final ctl = widget.ctl;
    final def = ctl.prodDef!;
    final c = context.c;
    final s = (r.data['seconds'] as num?) ?? 0;
    final over = stunOver(s, def);
    final lim = def.stunMax;
    final short = def.shortName(r.species);
    return _ItemRow(
      key: Key('sb-item-${r.slot}'),
      text: Text.rich(TextSpan(children: [
        TextSpan(text: '$short · ${fmtSec(s)} · ', style: TextStyle(color: c.ink, fontWeight: FontWeight.w600)),
        over
            ? TextSpan(text: 'OVER the limit of ${fmtNum(lim!)} s', style: TextStyle(color: c.no, fontWeight: FontWeight.w800))
            : TextSpan(text: 'OK', style: TextStyle(color: c.yes, fontWeight: FontWeight.w800)),
      ])),
      buttons: [
        if (over)
          MidButton('Raise non-conformance',
              key: Key('sb-nc-${r.slot}'),
              icon: Icons.report_outlined,
              color: c.no,
              borderColor: c.noLine,
              onPressed: ctl.closed
                  ? null
                  : () => showNcSheet(context, ctl, from: 'production', prefill: {
                        'area': 'Stunning',
                        'category': 'Animal welfare',
                        'description': 'Stun-to-bleed ${fmtSec(s)} on $short, limit ${fmtNum(lim!)} s (${def.stunRegulation}).',
                      })),
        MidButton('Remove', key: Key('sb-del-${r.slot}'), onPressed: ctl.prodReadOnly ? null : () => ctl.setProd(context, kStun, r.slot, null)),
      ],
    );
  }

  /// The bleeding value to add, or the reason it cannot be added.
  (num?, String?) _bleedValue() {
    final t = widget.ctl.prodUi.bleedTyped.text;
    final unit = widget.ctl.prodDef!.bleedUnit;
    if (isBlank(t)) return (null, null);
    final p = parseDecimal(t);
    if (p.error == 'too_many_decimals') return (null, precBad);
    if (p.value == null || p.value! <= 0) return (null, 'Type $unit as a number above 0');
    if (p.value! > maxBleedValue) return (null, 'At most ${fmtNum(maxBleedValue)} $unit');
    return (p.value, null);
  }

  Widget _bleed(BuildContext context) {
    final ctl = widget.ctl;
    final def = ctl.prodDef!;
    final ui = ctl.prodUi;
    final ro = ctl.prodReadOnly;
    final c = context.c;
    final unit = def.bleedUnit;
    final offered = sampleSpecies(ctl);
    final sel = pickedSpecies(ctl, ui.bleedSpecies, offered);
    final (value, refusal) = _bleedValue();
    final lim = bleedLimit(sel, def);
    final noLimit = [for (final s in offered) if (bleedLimit(s, def) == null) def.shortName(s)];
    Widget? res;
    if (refusal != null) {
      res = Text(refusal, style: TextStyle(color: c.no, fontWeight: FontWeight.w700));
    } else if (value != null) {
      res = lim == null
          ? Text('${fmtNum(value)} $unit: no limit for ${def.shortName(sel)} in ${def.bleedRegulation} (to be confirmed)', style: TextStyle(color: c.ink))
          : value < lim
              ? Text('${fmtNum(value)} $unit: BELOW ${fmtNum(lim)} $unit (flagged)', style: TextStyle(color: c.no, fontWeight: FontWeight.w700))
              : Text('${fmtNum(value)} $unit: ${fmtNum(lim)} $unit or more', style: TextStyle(color: c.yes, fontWeight: FontWeight.w700));
    }
    final samples = ctl.prod.rows(kBleed);

    Future<void> add() async {
      final v = value;
      if (v == null) return;
      final slot = nextFreeRow(ctl.prod, kBleed);
      if (slot == 0) return;
      final ok = await ctl.setProd(context, kBleed, slot, {'species': sel, 'value': v, 'unit': unit});
      if (!ok) return;
      ui.bleedTyped.clear();
      ctl.prodChanged();
    }

    return ImiCard(
      key: const Key('bleed-card'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, 'Bleeding time (a sample)'),
        if (def.bleedNote.isNotEmpty) Notice(NoticeKind.warn, key: const Key('bleed-tbc'), text: def.bleedNote),
        if (noLimit.isNotEmpty)
          Small('${noLimit.join(', ')} are not named in ${def.bleedRegulation}: no limit is applied to them until confirmed.',
              key: const Key('bleed-no-limit')),
        const SizedBox(height: 6),
        _speciesChips('blsel', offered, sel, (s) {
          ui.bleedSpecies = s;
          ctl.prodChanged();
        }),
        _label(context, 'Bleeding time in $unit'),
        const Small(precNote, key: Key('prec-note-bleed')),
        _typedRow(context,
            field: LimitedField(
              fieldKey: const Key('bleed-typed'),
              label: unit.isEmpty ? 'Time' : '${unit[0].toUpperCase()}${unit.substring(1)}',
              controller: ui.bleedTyped,
              max: Limits.value,
              enabled: !ro,
              keyboard: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => ctl.prodChanged(),
            ),
            result: res == null ? null : KeyedSubtree(key: const Key('bleed-typed-res'), child: res)),
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: MidButton('Add this sample', key: const Key('bleed-add'), icon: Icons.add, fill: true, onPressed: value != null && !ro ? add : null),
        ),
        const SizedBox(height: 6),
        Column(key: const Key('bleed-list'), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (final r in samples) _bleedRow(context, r),
          if (samples.isEmpty) const Small('No samples yet.'),
        ]),
      ]),
    );
  }

  Widget _bleedRow(BuildContext context, ProdRow r) {
    final ctl = widget.ctl;
    final def = ctl.prodDef!;
    final c = context.c;
    final v = (r.data['value'] as num?) ?? 0;
    final unit = (r.data['unit'] ?? def.bleedUnit).toString();
    final lim = bleedLimit(r.species, def);
    final below = bleedBelow(r.species, v, def);
    final short = def.shortName(r.species);
    return _ItemRow(
      key: Key('bleed-item-${r.slot}'),
      text: Text.rich(TextSpan(children: [
        TextSpan(text: '$short · ${fmtNum(v)} $unit · ', style: TextStyle(color: c.ink, fontWeight: FontWeight.w600)),
        if (lim == null)
          TextSpan(text: 'no limit set', style: TextStyle(color: c.muted))
        else if (below)
          TextSpan(text: 'BELOW ${fmtNum(lim)} $unit: flagged', style: TextStyle(color: c.no, fontWeight: FontWeight.w800))
        else
          TextSpan(text: 'OK', style: TextStyle(color: c.yes, fontWeight: FontWeight.w800)),
      ])),
      buttons: [
        if (below)
          MidButton('Raise non-conformance',
              key: Key('bleed-nc-${r.slot}'),
              icon: Icons.report_outlined,
              color: c.no,
              borderColor: c.noLine,
              onPressed: ctl.closed
                  ? null
                  : () => showNcSheet(context, ctl, from: 'production', prefill: {
                        'area': 'Bleeding',
                        'category': 'Animal welfare',
                        'description': 'Bleeding time ${fmtNum(v)} $unit on $short, below ${fmtNum(lim!)} $unit.',
                      })),
        MidButton('Remove', key: Key('bleed-del-${r.slot}'), onPressed: ctl.prodReadOnly ? null : () => ctl.setProd(context, kBleed, r.slot, null)),
      ],
    );
  }

  /// The typed box with its result beside it (under it on a narrow card).
  Widget _typedRow(BuildContext context, {required Widget field, Widget? result}) {
    final ts = context.textScale.clamp(1.0, 1.3);
    return LayoutBuilder(builder: (context, b) {
      final w = 150 * ts;
      if (b.maxWidth < w + 140) return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [field, ?result]);
      return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(width: w, child: field),
        if (result != null) ...[const SizedBox(width: 12), Expanded(child: Padding(padding: const EdgeInsets.only(top: 22), child: result))],
      ]);
    });
  }
}

// ================================================================ Detained / disease

/// What the phone knows of the vet's decision on a detained carcass: the server's (vet_detentions) first, else this phone's own entry.
class VetState {
  final String? outcome;
  final String? label;
  final String? mark;
  final bool waitingToSend;
  final bool awaitingVet;
  final String? refused;
  const VetState({this.outcome, this.label, this.mark, this.waitingToSend = false, this.awaitingVet = false, this.refused});
  bool get decided => outcome != null;
}

/// The server's entry of a detained carcass (record state `vet_detentions`, by row), or null.
Map<String, dynamic>? serverDetention(DayController ctl, int slot) {
  final s = ctl.rec?.data['server'];
  final l = s is Map ? s['vet_detentions'] : null;
  if (l is! List) return null;
  for (final x in l) {
    if (x is Map && x['slot'] == slot) return x.cast<String, dynamic>();
  }
  return null;
}

/// How this phone names a detained carcass to the server: its entry id once the server listed it, else the message that sent it.
({String key, String value})? detentionRef(DayController ctl, int slot) {
  final sd = serverDetention(ctl, slot);
  if (sd?['entry_id'] is String) return (key: 'detention_entry_id', value: sd!['entry_id'] as String);
  final m = (ctl.rec?.data['prodMsg'] as Map?)?['$kDetained#$slot'];
  if (m is String) return (key: 'detention_message_id', value: m);
  return null;
}

VetState vetStateOf(DayController ctl, int slot) {
  final sd = serverDetention(ctl, slot);
  final cur = sd?['current'];
  if (cur is Map && cur['outcome'] != null) {
    return VetState(
        outcome: cur['outcome'].toString(),
        label: (cur['outcome_label'] ?? vetOutcomes[cur['outcome']] ?? cur['outcome']).toString(),
        mark: cur['mark']?.toString(),
        awaitingVet: sd?['awaiting_vet_confirmation'] == true);
  }
  final marks = (ctl.rec?.data['vetMarks'] as Map?) ?? const {};
  final refs = <String>{
    if (sd?['entry_id'] is String) sd!['entry_id'] as String,
    if ((ctl.rec?.data['prodMsg'] as Map?)?['$kDetained#$slot'] is String) (ctl.rec!.data['prodMsg'] as Map)['$kDetained#$slot'] as String,
  };
  for (final r in refs) {
    final m = marks[r];
    if (m is! Map) continue;
    final name = [for (final v in ctl.vetList) if (v['person_id'] == m['vet_id']) v['display_name']].firstOrNull ?? 'the vet';
    if (m['refused'] != null) return VetState(refused: m['refused'].toString());
    final waiting = ((ctl.rec?.data['waiting_to_send'] as List?) ?? const []).contains(m['message_id']);
    return VetState(
        outcome: m['outcome']?.toString(),
        label: vetOutcomes[m['outcome']] ?? m['outcome']?.toString(),
        mark: 'entered by the inspector for $name',
        waitingToSend: waiting);
  }
  return const VetState();
}

class ProdDetained extends StatelessWidget {
  final DayController ctl;
  const ProdDetained({super.key, required this.ctl});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final ui = ctl.prodUi;
    final ro = ctl.prodReadOnly;
    final offered = sampleSpecies(ctl);
    final sp = offered.contains(ui.detSpecies) ? ui.detSpecies! : offered.first;
    final rows = ctl.prod.rows(kDetained);
    final open = rows.where((r) => !vetStateOf(ctl, r.slot).decided).length;
    final ready = !isBlank(ui.detNo.text) && !isBlank(ui.detReason.text);

    Future<void> add() async {
      final slot = nextFreeRow(ctl.prod, kDetained);
      if (slot == 0) return;
      final ok = await ctl.setProd(context, kDetained, slot,
          {'carcass_no': ui.detNo.text.trim(), 'species': sp, 'reason': ui.detReason.text.trim()});
      if (!ok) return;
      ui.detNo.clear();
      ui.detReason.clear();
      ctl.prodChanged();
    }

    final triggers = def.notifiableTrigger;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      ImiCard(
        key: const Key('det-card'),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _title(context, 'Detained for the vet'),
          if (def.detainedNote.isNotEmpty) Small(def.detainedNote),
          const SizedBox(height: 6),
          LimitedField(
            fieldKey: const Key('det-no'),
            label: 'Carcass number',
            hint: 'e.g. 112',
            controller: ui.detNo,
            max: maxCarcassNo,
            enabled: !ro,
            onChanged: (_) => ctl.prodChanged(),
          ),
          if (offered.length > 1) ...[
            _label(context, 'Species'),
            PickChips(
              keyPrefix: 'detsp',
              options: offered,
              selected: sp,
              labelOf: def.shortName,
              onPick: ro
                  ? null
                  : (s) {
                      ui.detSpecies = s;
                      ctl.prodChanged();
                    },
            ),
          ],
          LimitedField(
            fieldKey: const Key('det-reason'),
            label: 'Reason for detaining',
            hint: 'e.g. lesions in the liver, for the vet',
            controller: ui.detReason,
            max: maxDetainedReason,
            enabled: !ro,
            onChanged: (_) => ctl.prodChanged(),
          ),
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: MidButton('Add to the detained list', key: const Key('det-add'), icon: Icons.add, fill: true, onPressed: ready && !ro ? add : null),
          ),
        ]),
      ),
      ImiCard(
        key: const Key('det-list'),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Wrap(spacing: 10, runSpacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
            _title(context, 'Detained list'),
            LevelBadge(open > 0 ? 'warn' : 'ok', key: const Key('det-open'), text: '$open open'),
          ]),
          for (final r in rows) _DetainedItem(ctl: ctl, row: r),
          if (rows.isEmpty) const Padding(padding: EdgeInsets.only(top: 6), child: Small('Nothing detained.')),
        ]),
      ),
      ProdNotifiable(ctl: ctl),
      if (triggers.isNotEmpty)
        Notice(NoticeKind.note,
            key: const Key('trigger-note'),
            text: 'A condemnation of ${_orList(triggers)} raises the same alert by itself (trigger list to be confirmed).'),
    ]);
  }
}

String _orList(List<String> xs) => xs.length < 2 ? xs.join() : '${xs.sublist(0, xs.length - 1).join(', ')} or ${xs.last}';

class _DetainedItem extends StatelessWidget {
  final DayController ctl;
  final ProdRow row;
  const _DetainedItem({required this.ctl, required this.row});

  @override
  Widget build(BuildContext context) {
    final def = ctl.prodDef!;
    final c = context.c;
    final s = row.slot;
    final vs = vetStateOf(ctl, s);
    final at = (ctl.rec?.data['prodAt'] as Map?)?['$kDetained#$s'];
    final no = (row.data['carcass_no'] ?? '').toString();
    return Container(
      key: Key('det-item-$s'),
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: vs.decided ? c.surface : c.warnSoft,
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: Border.all(color: vs.decided ? c.line : c.warnLine),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(spacing: 10, runSpacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
          Text('Carcass $no · ${def.shortName(row.species)}', style: TextStyle(fontWeight: FontWeight.w800, color: c.ink, fontSize: 16)),
          LevelBadge(vs.decided ? 'ok' : 'warn', key: Key('det-status-$s'), text: vs.decided ? vs.label : 'Waiting for the vet'),
        ]),
        Small('${row.data['reason'] ?? ''}${at != null ? ' · detained ${hhmm(at)}' : ''}'),
        if (vs.decided)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text.rich(
              TextSpan(children: [
                const TextSpan(text: "Vet's decision: "),
                TextSpan(text: vs.label, style: const TextStyle(fontWeight: FontWeight.w800)),
                if (vs.mark != null) TextSpan(text: ' · ${vs.mark}'),
                if (vs.waitingToSend) const TextSpan(text: ' · saved, waiting to send'),
                if (vs.awaitingVet) const TextSpan(text: " · waiting for the vet's confirmation"),
              ]),
              key: Key('det-decided-$s'),
              style: TextStyle(color: c.ink, fontSize: minText),
            ),
          )
        else ...[
          if (vs.refused != null)
            Notice(NoticeKind.alert,
                text: "The vet's decision was NOT accepted by FSA. ${reasonText[vs.refused] ?? vs.refused}"),
          _VetForm(ctl: ctl, slot: s),
        ],
      ]),
    );
  }
}

class _VetForm extends StatelessWidget {
  final DayController ctl;
  final int slot;
  const _VetForm({required this.ctl, required this.slot});

  @override
  Widget build(BuildContext context) {
    final d = ctl.prodUi.vet(slot);
    final vets = ctl.vetList;
    final ref = detentionRef(ctl, slot);
    if (ref == null) {
      return const Padding(
        padding: EdgeInsets.only(top: 6),
        child: Small("This carcass is not on FSA's list on this device yet; the vet's decision can be entered once it is (with signal)."),
      );
    }
    if (vets.isEmpty) {
      return const Notice(NoticeKind.warn,
          key: Key('det-no-vets'),
          text: "No vet of this abattoir is on this device yet (the list comes with signal). The vet's decision can be entered once it is; "
              'the carcass stays on the list and blocks nothing.');
    }
    final partial = d.outcome == 'partially_condemned';
    final ready = d.outcome != null && d.vetId != null && d.paperSigned != null && (!partial || d.portion.text.trim().isNotEmpty);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      _label(context, "Vet's decision"),
      PickChips(
        keyPrefix: 'detdec-$slot',
        options: vetOutcomes.keys.toList(),
        selected: d.outcome,
        labelOf: (o) => vetOutcomes[o]!,
        colorOf: (o) => o == 'condemned' || o == 'partially_condemned' ? context.c.no : null,
        onPick: (o) {
          d.outcome = o;
          ctl.prodChanged();
        },
      ),
      if (partial)
        LimitedField(
          fieldKey: Key('det-portion-$slot'),
          label: 'Which portion was condemned? (required)',
          controller: d.portion,
          max: 200,
          onChanged: (_) => ctl.prodChanged(),
        ),
      _label(context, 'Which vet?'),
      PickChips(
        keyPrefix: 'detvet-$slot',
        options: [for (final v in vets) v['person_id'].toString()],
        selected: d.vetId,
        labelOf: (id) =>
            [
              for (final v in vets)
                if (v['person_id'].toString() == id) '${v['display_name']}${v['has_login'] == false ? ' (no login)' : ''}'
            ].firstOrNull ??
            id,
        onPick: (id) {
          d.vetId = id;
          ctl.prodChanged();
        },
      ),
      const SizedBox(height: 8),
      QuestionRow(
        question: Text('Did the vet sign the paper certificate?', style: TextStyle(fontWeight: FontWeight.w600, color: context.c.ink)),
        control: YesNo(
          keyPrefix: 'det-paper-$slot',
          value: d.paperSigned == null ? null : (d.paperSigned! ? 'yes' : 'no'),
          badValue: 'no',
          onPick: (v) {
            d.paperSigned = v == 'yes';
            ctl.prodChanged();
          },
        ),
      ),
      const Padding(
        padding: EdgeInsets.only(top: 6),
        child: Small("Entered by the inspector for the vet. The paper certificate keeps the vet's own signature."),
      ),
      Padding(
        padding: const EdgeInsets.only(top: 8),
        child: MidButton("Record the vet's decision",
            key: Key('det-record-$slot'),
            fill: true,
            onPressed: !ready
                ? null
                : () async {
                    final ok = await ctl.recordVet(context, {
                      ref.key: ref.value,
                      'vet_id': d.vetId,
                      'mode': 'inspector_for_vet',
                      'paper_signed': d.paperSigned,
                      'outcome': d.outcome,
                      if (partial) 'portion': d.portion.text.trim(),
                    });
                    if (ok) {
                      ctl.prodUi.dropVet(slot);
                      ctl.prodChanged();
                    }
                  }),
      ),
    ]);
  }
}

/// The Production notifiable-disease question: the same card as the Morning's (None / Suspected / Confirmed, the disease, the alert).
class ProdNotifiable extends StatefulWidget {
  final DayController ctl;
  const ProdNotifiable({super.key, required this.ctl});
  @override
  State<ProdNotifiable> createState() => _ProdNotifiableState();
}

class _ProdNotifiableState extends State<ProdNotifiable> {
  String _other = '';

  /// The disease names: the Morning form's notifiable list (the same list as the Morning), else the definition's trigger list.
  (List<String>, String?) _diseases() {
    FormItem? am;
    for (final i in widget.ctl.form?.items ?? const <FormItem>[]) {
      if (i.kind == 'notifiable') am = i;
    }
    if (am != null && am.diseaseList.isNotEmpty) return (am.diseaseList, am.raw['disease_list_note']?.toString());
    return ([...widget.ctl.prodDef!.notifiableTrigger, 'Other'], null);
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    final c = context.c;
    final nv = ctl.prod.notifiable ?? const {};
    final status = nv['status']?.toString();
    final disease = (nv['disease'] ?? '').toString();
    final raised = status == 'suspected' || status == 'confirmed';
    final ro = ctl.prodReadOnly;
    final opts = status == 'confirmed' ? const ['confirmed'] : (status == 'suspected' ? const ['suspected', 'confirmed'] : const ['none', 'suspected', 'confirmed']);
    final (list, note) = _diseases();
    void set(String s, String d) => ctl.setProd(context, kProdNotifiable, 1, {'status': s, 'disease': s == 'none' ? '' : d});
    return Container(
      key: const Key('notif-card-prod'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 14),
      decoration: BoxDecoration(
        color: raised ? c.noSoft : c.surface,
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: Border.all(color: raised ? c.noLine : c.line, width: raised ? 2 : 1),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _title(context, 'Suspected or confirmed notifiable disease found during inspection?'),
        const SizedBox(height: 8),
        PickChips(
          keyPrefix: 'pnotif',
          options: opts,
          selected: status,
          labelOf: (o) => o == 'none' ? 'No notifiable disease' : o[0].toUpperCase() + o.substring(1),
          colorOf: (o) => o == 'none' ? c.yes : c.no,
          onPick: ro ? null : (o) => set(o, disease),
        ),
        if (raised) ...[
          _label(context, 'Which disease?'),
          if (note != null) Padding(padding: const EdgeInsets.only(bottom: 6), child: Small('The names below are $note.')),
          PickChips(
            keyPrefix: 'pdisease',
            options: list.where((x) => x != 'Other').toList(),
            selected: disease,
            onPick: ro ? null : (d) => set(status!, d),
          ),
          if (!ro && list.contains('Other')) ...[
            LimitedField(fieldKey: const Key('pdisease-other'), label: 'Other disease: type the name', max: Limits.disease, onChanged: (v) => setState(() => _other = v)),
            Align(
              alignment: Alignment.centerLeft,
              child: MidButton('Use this name', onPressed: _other.trim().isEmpty ? null : () => set(status!, _other.trim())),
            ),
          ],
          Notice(NoticeKind.stop,
              key: const Key('notif-alert-prod'),
              text: 'Notifiable disease: ${status == 'confirmed' ? 'confirmed' : 'suspected'} ${disease.isEmpty ? '(name it)' : disease}. '
                  'The regional managers and the IMI manager are alerted.'),
          const Small('An alert that has been raised stays raised: an e-mail cannot be called back. A suspected case can be upgraded to confirmed.'),
        ],
      ]),
    );
  }
}
