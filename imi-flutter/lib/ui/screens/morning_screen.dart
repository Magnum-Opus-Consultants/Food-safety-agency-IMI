// MORNING: the form rendered from its definition, grouped by section, each item coloured by the rule findings; then the decision
// "Slaughter MAY commence / may NOT commence" (reasons required for may NOT) and a preview of the report.
import 'package:material_ui/material_ui.dart';

import 'package:printing/printing.dart';

import '../day_controller.dart';
import '../morning_pdf.dart';
import '../model.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/raised_today.dart';
import '../words.dart';
import 'morning_items.dart';
import 'nc_sheet.dart';
import '../../core/perf_counters.dart';

const decisionTab = '__decision';

/// The Morning sections of a form, worked out once per form (the form objects are kept while the form is the same).
final Expando<List<FormSection>> _sectionsOf = Expando('morning sections');

class MorningScreen extends StatefulWidget {
  final DayController ctl;
  const MorningScreen({super.key, required this.ctl});
  @override
  State<MorningScreen> createState() => _MorningScreenState();
}

class _MorningScreenState extends State<MorningScreen> {
  /// The chosen section lives on the controller (not in this State, not in the reloaded record): a reload never resets it.
  String? get _sec => widget.ctl.morningSection;
  final _scroll = ScrollController();

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  List<String> _keysOf(FormSection s) {
    final v = widget.ctl.view;
    final out = <String>[];
    for (final i in s.items) {
      out.add(i.key);
      if (i.perChiller) {
        for (var n = 1; n <= v.chillers; n++) {
          out.add('${i.key}#$n');
        }
      } else {
        out.add('${i.key}#1');
        for (final n in v.slotsOf(i.key)) {
          out.add('${i.key}#$n');
        }
      }
    }
    return out;
  }

  String _sectionLevel(FormSection s) {
    final v = widget.ctl.view;
    final keys = _keysOf(s);
    final any = keys.any((k) => v.value(k) != null);
    final w = widget.ctl.findings.worst(keys, answered: any);
    if (!any && (w == 'missing' || w == 'ok')) return 'none';
    return w;
  }

  void _pick(String s) {
    setState(() => widget.ctl.morningSection = s);
    if (_scroll.hasClients) _scroll.jumpTo(0);
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    return OnstageListenableBuilder(
      listenable: ctl,
      builder: (context, _) {
        assert(PerfCounters.bump('build.Morning'));
        final form = ctl.form;
        if (form == null) {
          return const ImiScaffold(
              title: 'Morning', body: Notice(NoticeKind.alert, text: 'The form for this day is not on this device yet. Open the app with signal.'));
        }
        final sections = _sectionsOf[form] ??= form.sections(form.morningItems);
        final names = [...sections.map((s) => s.name), decisionTab];
        final cur = names.contains(_sec) ? _sec! : names.first;
        final idx = names.indexOf(cur);
        final c = context.c;

        Widget navItem(String n, {bool rail = false}) {
          final sec = n == decisionTab ? null : sections.firstWhere((s) => s.name == n);
          final level = sec == null ? (ctl.view.latestMay == null ? 'none' : (ctl.view.latestMay! ? 'ok' : 'fail')) : _sectionLevel(sec);
          final dot = levelLine(context, level);
          final on = n == cur;
          final label = n == decisionTab ? 'Decision' : n;
          if (!rail) {
            return Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                key: Key('sec-$label'),
                selected: on,
                showCheckmark: false,
                onSelected: (_) => _pick(n),
                avatar: Icon(Icons.circle, size: 10, color: level == 'none' ? c.muted : dot),
                label: Text(label, style: TextStyle(fontSize: minText, color: on ? c.brand : c.ink, fontWeight: FontWeight.w700)),
                materialTapTargetSize: MaterialTapTargetSize.padded,
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                // The mock-up's step tabs (.subtabs): grey with a 2 px line, the open one green.
                backgroundColor: c.chip,
                selectedColor: c.brandSoft,
                side: BorderSide(color: on ? c.brand : c.line, width: 2),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
              ),
            );
          }
          return Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Material(
              color: on ? c.brandSoft : c.chip,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius), side: BorderSide(color: on ? c.brand : c.line, width: 2)),
              child: InkWell(
                key: Key('sec-$label'),
                borderRadius: BorderRadius.circular(ImiSize.radius),
                onTap: () => _pick(n),
                child: Container(
                  constraints: const BoxConstraints(minHeight: ImiSize.touch),
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  child: Row(children: [
                    // Label left (wraps inside its own space), status always on the right: every row lines up.
                    Expanded(
                      flex: 3,
                      child: Text(label,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: minText, color: on ? c.brand : c.ink, fontWeight: on ? FontWeight.w700 : FontWeight.w500)),
                    ),
                    const SizedBox(width: 8),
                    // The badge shrinks (never overflows) when the list is narrow or the text is large.
                    Flexible(
                      flex: 2,
                      child: Align(
                        alignment: Alignment.centerRight,
                        child: FittedBox(fit: BoxFit.scaleDown, child: LevelBadge(level)),
                      ),
                    ),
                  ]),
                ),
              ),
            ),
          );
        }

        final content = cur == decisionTab
            ? DecisionPanel(ctl: ctl)
            : SectionView(ctl: ctl, section: sections.firstWhere((s) => s.name == cur));

        // No Back on the Decision tab: it is the end of the Morning, and the sections are one tap away above.
        final hasBack = idx > 0 && cur != decisionTab;
        final hasNext = idx < names.length - 1;
        final nextLabel = !hasNext ? '' : (names[idx + 1] == decisionTab ? 'Next: Decision' : 'Next: ${names[idx + 1]}');
        final stepper = Padding(
          padding: const EdgeInsets.only(top: 12),
          child: LayoutBuilder(builder: (context, box) {
            // A phone: Back and Next share the row, equal heights. A wider pane: Back on the left, Next on the right, each its own size.
            if (box.maxWidth < ImiSize.compact) {
              return IntrinsicHeight(
                child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  if (hasBack) Expanded(child: MidButton('Back', icon: Icons.arrow_back, fill: true, onPressed: () => _pick(names[idx - 1]))),
                  if (hasBack && hasNext) const SizedBox(width: 10),
                  if (hasNext)
                    Expanded(child: BigButton(nextLabel, key: const Key('sec-next'), expand: true, onPressed: () => _pick(names[idx + 1]))),
                ]),
              );
            }
            return Row(children: [
              if (hasBack) MidButton('Back', icon: Icons.arrow_back, onPressed: () => _pick(names[idx - 1])),
              const Spacer(),
              if (hasNext) BigButton(nextLabel, key: const Key('sec-next'), expand: false, onPressed: () => _pick(names[idx + 1])),
            ]);
          }),
        );

        final body = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (ctl.closed)
            const Notice(NoticeKind.ok, icon: Icons.lock_outline, text: 'This day is submitted. Shown read-only.'),
          SectionTitle(cur == decisionTab ? 'Decision' : cur),
          if (!ctl.closed)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Small(cur == decisionTab
                  ? 'Check what is still missing, then record the decision.'
                  : 'Answer each question. Anything not in order shows in red.'),
            ),
          content,
          stepper,
        ]);

        // Two panes (sections list beside the questions) when both get their room, or on a phone on its side (the list beside saves
        // the height the chip bar would take); otherwise the section picker on top.
        final screen = MediaQuery.sizeOf(context);
        final screenW = screen.width;
        final wide = screenW >= 900 * context.textScale.clamp(1.0, 1.3) || (screenW >= 700 && screenW > screen.height);
        final railW = screenW >= 1100 ? 300.0 : (screenW >= 900 ? 260.0 : 220.0);
        final code = ctl.view.abattoirCode;
        return Scaffold(
          appBar: imiAppBar(context, title: screenW < ImiSize.compact || code.isEmpty ? 'Morning' : 'Morning · $code', actions: [
            Padding(
              padding: EdgeInsets.symmetric(vertical: context.short ? 4 : 8),
              child: NcButton(
                  short: !context.wide, iconOnly: screenW < 400, onPressed: () => showNcSheet(context, ctl, from: 'morning')),
            ),
          ]),
          body: SafeArea(
            top: false,
            child: Column(children: [
              if (!wide)
                Container(
                  constraints: BoxConstraints(minHeight: context.short ? 52 : 60),
                  decoration: BoxDecoration(border: Border(bottom: BorderSide(color: c.line))),
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    padding: EdgeInsets.symmetric(horizontal: 12, vertical: context.short ? 2 : 6),
                    child: Row(children: [for (final n in names) navItem(n)]),
                  ),
                ),
              Expanded(
                child: wide
                    ? Align(
                        alignment: Alignment.topCenter,
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 1280),
                          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            SizedBox(
                              width: railW,
                              // A handful of sections: all built (a short window scrolls them).
                              child: SingleChildScrollView(
                                padding: EdgeInsets.all(railW < 260 ? 12 : 16),
                                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                                  Text(form.title,
                                      maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(color: c.muted, fontSize: minText)),
                                  const SizedBox(height: 8),
                                  for (final n in names) navItem(n, rail: true),
                                ]),
                              ),
                            ),
                            VerticalDivider(width: 1, color: c.line),
                            Expanded(
                              child: Align(
                                alignment: Alignment.topCenter,
                                child: ConstrainedBox(
                                  constraints: const BoxConstraints(maxWidth: ImiSize.maxContent),
                                  child: SingleChildScrollView(
                                      controller: _scroll,
                                      padding: EdgeInsets.fromLTRB(railW < 260 ? 16 : 24, 16, railW < 260 ? 16 : 24, 40),
                                      child: body),
                                ),
                              ),
                            ),
                          ]),
                        ),
                      )
                    : Align(
                        alignment: Alignment.topCenter,
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: ImiSize.maxContent),
                          child: SingleChildScrollView(controller: _scroll, padding: const EdgeInsets.fromLTRB(16, 8, 16, 40), child: body),
                        ),
                      ),
              ),
            ]),
          ),
        );
      },
    );
  }
}

/// Result + decision: what is missing / not in order, the commence hints, the decision, reasons, earlier decisions, preview.
class DecisionPanel extends StatefulWidget {
  final DayController ctl;
  const DecisionPanel({super.key, required this.ctl});
  @override
  State<DecisionPanel> createState() => _DecisionPanelState();
}

class _DecisionPanelState extends State<DecisionPanel> {
  // The chosen verdict and the typed texts live on the controller, so a reload or a rebuild of this panel keeps them.
  bool? get _may => widget.ctl.pickedVerdict;
  set _may(bool? v) => widget.ctl.pickedVerdict = v;
  TextEditingController get _reasons => widget.ctl.reasonsText;
  TextEditingController get _res => widget.ctl.resolutionText;
  bool _busy = false;

  bool get _needsResolution {
    final v = widget.ctl.view;
    return v.needsResolution;
  }

  bool get _canRecord {
    final ctl = widget.ctl;
    final r = _reasons.text.trim();
    if (_may == null || _busy || ctl.closed) return false;
    if (_may == false) return r.isNotEmpty;
    if (!ctl.mayEnabled || _needsResolution) return false;
    return !ctl.mayNeedsReasons || r.isNotEmpty;
  }

  Future<void> _record() async {
    setState(() => _busy = true);
    final ok = await widget.ctl.decide(context, may: _may!, reasons: _reasons.text.trim());
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (ok) {
        _may = null;
        _reasons.clear();
      }
    });
  }

  Future<void> _resolve() async {
    final ctl = widget.ctl;
    final text = _res.text.trim();
    setState(() => _busy = true);
    final ok = await ctl.resolve(context, text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (ok) _res.clear();
    });
  }

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.DecisionPanel'));
    final ctl = widget.ctl;
    final v = ctl.view;
    final c = context.c;
    final missing = ctl.stillMissing;
    final fails = ctl.list('fails');
    final hints = ctl.list('hints');
    final lotFindings = ctl.list('lot_findings');
    final shortReadings = ((ctl.decision['short_readings'] as List?) ?? const []).whereType<Map>().toList();
    final latest = v.latest;
    final ro = ctl.closed;

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (missing.isNotEmpty)
        ImiCard(
          key: const Key('still-missing'),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Still missing (${missing.length})', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
            for (final m in missing) Padding(padding: const EdgeInsets.only(top: 4), child: Text('• ${displayLine(m)}')),
          ]),
        )
      else
        const Notice(NoticeKind.ok, key: Key('complete'), text: 'Pre-operational inspection and ante-mortem are complete.'),
      if (fails.isNotEmpty)
        Notice(NoticeKind.alert,
            key: const Key('not-in-order'),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Not in order'),
              for (final f in fails) Text('• ${displayLine(f)}', style: const TextStyle(fontWeight: FontWeight.w500)),
            ])),
      if (lotFindings.isNotEmpty)
        Notice(NoticeKind.warn,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Lot findings (not a stop: you decide)'),
              for (final f in lotFindings) Text('• ${displayLine(f)}', style: const TextStyle(fontWeight: FontWeight.w500)),
            ])),
      if (hints.isNotEmpty)
        Notice(NoticeKind.warn,
            key: const Key('commence-hints'),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('These usually mean slaughter may NOT commence. The decision is yours.'),
              for (final h in hints) Text('• ${displayLine(h)}', style: const TextStyle(fontWeight: FontWeight.w500)),
            ])),
      if (shortReadings.isNotEmpty)
        Notice(NoticeKind.alert,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text("Fewer readings than the abattoir's own number:"),
              for (final x in shortReadings)
                Text('• ${answerName(ctl.form?.raw, x['item_key'].toString()).replaceFirst(RegExp(r' reading$'), '')}: '
                    "${x['complete']} complete readings, the abattoir's number is ${x['required']}",
                    style: const TextStyle(fontWeight: FontWeight.w500)),
              const Text("Slaughter MAY commence needs at least the abattoir's number. A day recorded with fewer alerts the regional manager.",
                  style: TextStyle(fontWeight: FontWeight.w500)),
            ])),
      // The day's non-conformances, to review before the decision (as the mock-up's "Raised today").
      RaisedToday(ctl: ctl),
      if (latest != null)
        Notice(
          v.stale ? NoticeKind.alert : (v.latestMay! ? NoticeKind.ok : NoticeKind.stop),
          key: const Key('decision-now'),
          text: v.stale
              ? 'Out of date: the inspection changed after the decision of ${hhmm(latest['at'])}. Record the decision again.'
              : '${v.latestMay! ? 'Slaughter MAY commence' : 'Slaughter may NOT commence. This is an instruction, not a warning.'} '
                  '(${hhmm(latest['at'])})${(latest['reasons'] ?? '').toString().isNotEmpty ? ': ${latest['reasons']}' : ''}',
        ),
      // What "Slaughter MAY commence" still needs, said plainly (it was one small grey line: McAuley, Alpha test of 27 Nov 2026,
      // could not find why MAY stayed off: an ante-mortem lot needed its action taken, and the earlier may NOT needed its resolution).
      if (!ro && (!ctl.mayEnabled || _needsResolution))
        Notice(NoticeKind.warn,
            key: const Key('may-needs'),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('To record "Slaughter MAY commence":', style: TextStyle(fontWeight: FontWeight.w800)),
              if (!ctl.mayEnabled)
                for (final m in (missing.isEmpty ? const ['Answer every question of the Morning'] : missing))
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text('• ${displayLine(m)}', key: Key('may-needs-$m')),
                  ),
              if (_needsResolution)
                const Padding(
                  padding: EdgeInsets.only(top: 4),
                  child: Text('• Write what was fixed under "Resolved: what was fixed?" below, then tap "Record: resolved".',
                      key: Key('may-needs-resolution')),
                ),
              const Padding(
                padding: EdgeInsets.only(top: 6),
                child: Text('"Slaughter may NOT commence" (with reasons) can be recorded at any time.',
                    style: TextStyle(fontWeight: FontWeight.w400)),
              ),
            ])),
      if (_needsResolution && !ro)
        ImiCard(
          border: c.noLine,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Text('Resolved: what was fixed?', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
            LimitedField(label: 'What was resolved', controller: _res, max: Limits.text, multiline: true, onChanged: (_) => setState(() {})),
            Align(
              alignment: Alignment.centerLeft,
              child: MidButton('Record: resolved', onPressed: _busy || _res.text.trim().isEmpty ? null : _resolve),
            ),
          ]),
        ),
      if (!ro) ...[
        const SizedBox(height: 12),
        LayoutBuilder(builder: (context, box) {
          final mayBtn = _DecisionButton(
            key: const Key('dec-may'),
            label: 'Slaughter MAY commence',
            on: _may == true,
            color: c.yes,
            fill: c.brandFill,
            soft: c.yesSoft,
            onTap: ctl.mayEnabled ? () => setState(() => _may = true) : null,
          );
          final notBtn = _DecisionButton(
            key: const Key('dec-not'),
            label: 'Slaughter may NOT commence',
            on: _may == false,
            color: c.no,
            fill: c.noFill,
            soft: c.noSoft,
            onTap: () => setState(() => _may = false),
          );
          if (box.maxWidth >= 480 * context.textScale.clamp(1.0, 1.6)) {
            return atStart(ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: ImiSize.decisionMax),
              child: IntrinsicHeight(
                child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Expanded(child: mayBtn),
                  const SizedBox(width: 12),
                  Expanded(child: notBtn),
                ]),
              ),
            ));
          }
          return Column(children: [mayBtn, const SizedBox(height: 10), notBtn]);
        }),
        if (_may == true && _needsResolution)
          const Notice(NoticeKind.alert, text: 'Record what was resolved first.'),
        const SizedBox(height: 8),
        LimitedField(
          fieldKey: const Key('dec-reasons'),
          label: _may == false
              ? 'Reasons (required)'
              : _may == true
                  ? (ctl.mayNeedsReasons ? 'Reasons (required: items are not in order)' : 'Reasons (optional)')
                  : 'Reasons',
          controller: _reasons,
          max: Limits.text,
          multiline: true,
          onChanged: (_) => setState(() {}),
        ),
        if (fails.isNotEmpty)
          Align(
            alignment: Alignment.centerLeft,
            child: MidButton('Use the items not in order', onPressed: () {
              _reasons.text = clip(fails.join('; '), Limits.text);
              setState(() {});
            }),
          ),
        const SizedBox(height: 12),
        BigButton(
          'Record the decision',
          key: const Key('dec-record'),
          kind: _may == false ? BtnKind.danger : BtnKind.primary,
          onPressed: _canRecord ? _record : null,
        ),
        if (_may == null) const Padding(padding: EdgeInsets.only(top: 6), child: Small('Choose MAY or may NOT first.')),
      ],
      if (v.decisions.length > 1) ...[
        const SizedBox(height: 16),
        Text('Earlier decisions', style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
        for (final d in v.decisions.sublist(0, v.decisions.length - 1))
          Small('${(d['verdict'] == 'may' || d['may'] == true) ? 'MAY' : 'may NOT'} at ${hhmm(d['at'])}'
              '${(d['reasons'] ?? '').toString().isNotEmpty ? ': ${d['reasons']}' : ''}'),
      ],
      const SizedBox(height: 16),
      MidButton('Preview the Morning report', key: const Key('preview'), icon: Icons.description_outlined, expand: true,
          onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => MorningPreview(ctl: ctl), fullscreenDialog: true))),
    ]);
  }
}

class _DecisionButton extends StatelessWidget {
  final String label;
  final bool on;
  final Color color, fill, soft;
  final VoidCallback? onTap;
  const _DecisionButton(
      {super.key, required this.label, required this.on, required this.color, required this.fill, required this.soft, this.onTap});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return SizedBox(
      width: double.infinity,
      child: OutlinedButton(
        onPressed: onTap,
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(0, 52),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          backgroundColor: on ? fill : soft,
          foregroundColor: on ? Colors.white : color,
          disabledForegroundColor: c.muted,
          disabledBackgroundColor: c.chip,
          side: BorderSide(color: onTap == null ? c.line : (on ? fill : color), width: 2),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
          textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w700),
        ),
        child: TickLabel(label, on: on),
      ),
    );
  }
}

/// The report preview for the abattoir manager (nothing is sent from here).
class MorningPreview extends StatelessWidget {
  final DayController ctl;
  const MorningPreview({super.key, required this.ctl});

  Future<void> _pdf(BuildContext context, {required bool share}) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      final bytes = await morningReportPdf(ctl);
      final name = morningPdfName(ctl);
      if (share) {
        await Printing.sharePdf(bytes: bytes, filename: name);
      } else {
        await Printing.layoutPdf(onLayout: (_) async => bytes, name: name);
      }
    } catch (e) {
      messenger.showSnackBar(SnackBar(content: Text('The PDF could not be made. Try again. ($e)')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final form = ctl.form!;
    final v = ctl.view;
    final c = context.c;
    final latest = v.latest;
    final rows = <Widget>[];
    for (final s in form.sections(form.morningItems)) {
      final entries = <MapEntry<String, dynamic>>[];
      for (final i in s.items) {
        final slots = i.perChiller ? List.generate(v.chillers, (n) => n + 1) : (v.slotsOf(i.key).isEmpty ? [1] : v.slotsOf(i.key));
        for (final n in slots) {
          entries.add(MapEntry('${i.key}#$n', v.value('${i.key}#$n')));
        }
      }
      rows.add(Padding(padding: const EdgeInsets.only(top: 16, bottom: 6), child: Text(s.name, style: Theme.of(context).textTheme.titleMedium)));
      for (final e in entries) {
        final level = ctl.findings.worst([e.key], answered: e.value != null);
        final (fg, _) = levelColors(context, level);
        rows.add(Container(
          padding: const EdgeInsets.symmetric(vertical: 10),
          decoration: BoxDecoration(border: Border(bottom: BorderSide(color: c.line))),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(flex: 3, child: Text(displayLine(answerName(form.raw, e.key)), style: TextStyle(color: c.ink))),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: Text(answerText(e.value),
                  textAlign: TextAlign.right,
                  style: TextStyle(fontWeight: FontWeight.w700, color: e.value == null ? c.muted : (level == 'fail' ? fg : c.ink))),
            ),
          ]),
        ));
      }
    }
    return ImiScaffold(
      title: 'Morning report preview',
      body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Small('The report for the abattoir manager. Nothing is sent from here.'),
        const SizedBox(height: 10),
        // The same report as an A4 PDF: Download (Android's "Save as PDF") or Share (WhatsApp, e-mail, Drive...).
        Wrap(spacing: 10, runSpacing: 10, children: [
          BigButton('Download PDF', key: const Key('preview-pdf-download'), icon: Icons.picture_as_pdf_outlined, expand: false,
              onPressed: () => _pdf(context, share: false)),
          MidButton('Share PDF', key: const Key('preview-pdf-share'), icon: Icons.share_outlined, onPressed: () => _pdf(context, share: true)),
        ]),
        const SizedBox(height: 12),
        Text('${v.abattoirName.isEmpty ? v.abattoirCode : '${v.abattoirCode} · ${v.abattoirName}'} · ${ctl.rec!.date}${v.shift.isNotEmpty ? ' · ${v.shift}' : ''}',
            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 17, color: c.ink)),
        Small('${form.title}${form.version != null ? ' (version ${form.version})' : ''}'),
        const SizedBox(height: 8),
        if (latest == null)
          const Notice(NoticeKind.warn, text: 'No decision recorded yet.')
        else
          Notice(v.latestMay! ? NoticeKind.ok : NoticeKind.stop,
              text: '${v.latestMay! ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} at ${hhmm(latest['at'])}'
                  '${(latest['reasons'] ?? '').toString().isNotEmpty ? '. Reasons: ${latest['reasons']}' : ''}${v.stale ? ' (out of date)' : ''}'),
        ...rows,
      ]),
    );
  }
}
