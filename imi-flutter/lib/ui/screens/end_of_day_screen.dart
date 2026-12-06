// END OF DAY: summary, other issues, sign and submit (confirm). A submitted day cannot be changed by the inspector.
import 'package:material_ui/material_ui.dart';

import '../../rules/production_rules.dart';
import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/raised_today.dart';
import '../widgets/signature_pad.dart';
import '../words.dart';
import 'nc_sheet.dart';
import 'production_parts.dart' show vetStateOf;

class EndOfDayScreen extends StatefulWidget {
  final DayController ctl;
  const EndOfDayScreen({super.key, required this.ctl});
  @override
  State<EndOfDayScreen> createState() => _EndOfDayScreenState();
}

class _EndOfDayScreenState extends State<EndOfDayScreen> {
  final _other = TextEditingController();
  final _sig = SignatureController();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _sig.addListener(() => setState(() {}));
  }

  @override
  void dispose() {
    _other.dispose();
    _sig.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final ctl = widget.ctl;
    if (ctl.closeBlocker != null) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        scrollable: true,
        title: const Text('Submit and close the day?'),
        content: const Text(
            'After you submit, this day cannot be changed on this device. A correction goes through the regional manager.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Not yet')),
          FilledButton(key: const Key('eod-confirm'), onPressed: () => Navigator.pop(c, true), child: const Text('Submit')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _busy = true);
    final png = await _sig.toPngDataUrl();
    if (!mounted) return;
    if (png == null) {
      setState(() => _busy = false);
      return;
    }
    await ctl.close(context, signaturePng: png, otherIssues: _other.text.trim().isEmpty ? null : _other.text.trim());
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    return OnstageListenableBuilder(
      listenable: ctl,
      builder: (context, _) {
        final v = ctl.view;
        final summary = _summary(context);
        final blocker = ctl.closeBlocker;
        final refusal = ctl.closeRefusal;
        final Widget action = ctl.closed
            ? Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (ctl.closePending)
                  Notice(NoticeKind.warn,
                      key: const Key('eod-pending'),
                      icon: Icons.cloud_upload_outlined,
                      text: 'Saved, waiting to send${v.closedAt != null ? ' (signed at ${hhmm(v.closedAt)})' : ''}. '
                          'The day is submitted once FSA accepts it.')
                else
                  Notice(NoticeKind.ok,
                      key: const Key('eod-submitted'),
                      icon: Icons.lock_outline,
                      text: 'Submitted${v.closedAt != null ? ' at ${hhmm(v.closedAt)}' : ''}. A correction goes through the regional manager.'),
                if (v.otherIssues.isNotEmpty)
                  ImiCard(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Other issues', style: TextStyle(fontWeight: FontWeight.w700, color: context.c.ink)),
                      const SizedBox(height: 4),
                      Text(v.otherIssues),
                    ]),
                  ),
              ])
            : Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (refusal != null)
                  Notice(NoticeKind.alert,
                      key: const Key('eod-refused'),
                      text: 'FSA did not accept the submit: $refusal The day is open again.'),
                const SectionTitle('Other issues'),
                LimitedField(
                  fieldKey: const Key('eod-other'),
                  label: 'Other issues of the day (optional)',
                  controller: _other,
                  max: Limits.text,
                  multiline: true,
                ),
                const SectionTitle('Sign and submit'),
                if (blocker != null) ...[
                  // screens.js: the signature pad shows only with a decision that is not out of date and a complete Morning.
                  Notice(NoticeKind.warn, key: const Key('eod-blocked'), text: blocker),
                  const SizedBox(height: 12),
                  const BigButton('Submit and close the day', key: Key('eod-submit'), onPressed: null),
                ] else ...[
                  SignaturePad(controller: _sig),
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton(onPressed: _sig.isEmpty ? null : _sig.clear, child: const Text('Clear the signature')),
                  ),
                  const SizedBox(height: 4),
                  BigButton('Submit and close the day', key: const Key('eod-submit'), onPressed: _busy || _sig.isEmpty ? null : _submit),
                  if (_sig.isEmpty) const Padding(padding: EdgeInsets.only(top: 6), child: Small('Sign with your finger first.')),
                ],
              ]);
        return ImiScaffold(
          title: 'End of day · ${v.abattoirCode}',
          maxWidth: ImiSize.maxWide,
          actions: const [SyncChip()],
          body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Small(ctl.closed ? 'This day is submitted.' : 'Check the summary, add other issues, then sign and submit.'),
            const SizedBox(height: 8),
            if (!ctl.closed)
              Align(alignment: Alignment.centerLeft, child: NcButton(onPressed: () => showNcSheet(context, ctl, from: 'eod'))),
            const SizedBox(height: 4),
            // Summary and signing side by side when each half gets about 360; one above the other otherwise.
            LayoutBuilder(builder: (context, box) {
              if (box.maxWidth >= 744 * context.textScale.clamp(1.0, 1.6)) {
                return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Expanded(child: summary),
                  const SizedBox(width: 24),
                  Expanded(child: action),
                ]);
              }
              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [summary, action]);
            }),
          ]),
        );
      },
    );
  }

  Widget _summary(BuildContext context) {
    final ctl = widget.ctl;
    final v = ctl.view;
    final c = context.c;
    final may = v.latestMay;
    final ncs = raisedToday(ctl); // this day's only: FSA's CARs of the day and those raised here not yet received (no earlier days)
    final amProblems = ((ctl.decision['am_problems'] as List?) ?? const []).map((k) => answerName(ctl.form?.raw, k.toString())).toList();
    final notif = v.value('am.notifiable#1');
    // The label keeps a column wide enough for its longest word ("Non-conformances"); on a narrow card (or with large text) the
    // label goes above its value, so a word is never broken in the middle.
    final ts = context.textScale.clamp(1.0, 2.0);
    final labelW = 156 * ts;
    Widget line(String k, String val, {Color? color}) => LayoutBuilder(builder: (context, box) {
          final label = Text(k, style: TextStyle(color: c.muted));
          final value = Text(val, style: TextStyle(fontWeight: FontWeight.w700, color: color));
          if (box.maxWidth < labelW + 120 * ts) {
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 5),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [label, value]),
            );
          }
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(width: labelW, child: label),
              const SizedBox(width: 8),
              Expanded(child: value),
            ]),
          );
        });
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const SectionTitle('Summary'),
      ImiCard(
        key: const Key('eod-summary'),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          line('Abattoir', [v.abattoirCode, v.abattoirName].where((x) => x.isNotEmpty).join(' · ')),
          line('Date', '${ctl.rec!.date}${v.shift.isNotEmpty ? ' · ${v.shift}' : ''}'),
          line(
            'Pre-op decision',
            may == null
                ? 'No decision recorded'
                : '${may ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} at ${hhmm(v.latest?['at'])}${ctl.decisionStale ? ' (out of date)' : ''}',
            color: may == null ? c.warn : (may ? c.yes : c.no),
          ),
          line('Morning', ctl.stillMissing.isEmpty ? 'Complete' : '${ctl.stillMissing.length} still missing',
              color: ctl.stillMissing.isEmpty ? c.yes : c.warn),
          line('Not in order', ctl.list('fails').isEmpty ? 'None' : ctl.list('fails').map(displayLine).join('; '),
              color: ctl.list('fails').isEmpty ? null : c.no),
          line('Ante-mortem', amProblems.isEmpty ? 'No findings' : amProblems.join('; '), color: amProblems.isEmpty ? null : c.warn),
          ..._production(context, line),
          if (notif != null) line('Notifiable disease', answerText(notif)),
          line('Non-conformances', ncs.isEmpty ? 'None raised' : ncs.map((n) => '${n['level']}: ${n['description']}').join('\n')),
        ]),
      ),
    ]);
  }

  /// The production totals (the design's summary lines and species table): the part's state, each line recorded, each species
  /// (head, units, carcasses and offal condemned), the legal unit sum, the samples and their flags, the detained carcasses.
  List<Widget> _production(BuildContext context, Widget Function(String k, String v, {Color? color}) line) {
    final ctl = widget.ctl;
    final v = ctl.view;
    final c = context.c;
    final def = ctl.prodDef;
    final e = ctl.prod;
    final at = (ctl.rec!.data['prodAt'] as Map?)?['$kComplete#1'];
    final state = v.prodLocked
        ? ('No slaughter today: slaughter may NOT commence${e.started ? ' (entries made before the decision are kept)' : ''}', c.no)
        : e.complete
            ? ('Completed${at != null ? ' at ${hhmm(at)}' : ''}', c.yes)
            : e.started
                ? ('In progress: "Production complete" not recorded yet', c.warn)
                : ('Nothing recorded', null);
    final out = <Widget>[KeyedSubtree(key: const Key('eod-prod'), child: line('Production', state.$1, color: state.$2))];
    if (def == null || !e.started) return out;
    final setup = ctl.prodSetup;
    final sched = def.speciesGroup == 'poultry' ? 9 : 8;
    for (final l in setup.lines) {
      if (!lineHasEvidence(def, l, e)) continue;
      final n = l.lineNo;
      final heads = {for (final sp in l.species) if (def.speciesIndex(sp) > 0) sp: e.head(def, n, sp)};
      final cn = e.carcassRows(line: n).fold(0, (a, r) => a + r.number);
      final on = e.offalRows(line: n).fold(0, (a, r) => a + r.number);
      final noneC = cn == 0 && l.species.any((sp) => e.noneCarcass(n, sp) != null);
      final noneO = on == 0 && l.species.any((sp) => e.noneOffal(n, sp) != null);
      out.add(KeyedSubtree(
        key: Key('eod-prod-line-$n'),
        child: line('${l.name} (Schedule $sched)',
            '${countText(def, heads)} · ${noneC ? 'No carcasses condemned today (confirmed)' : 'carcasses $cn'} · ${noneO ? 'No offal condemned today (confirmed)' : 'offal $on'}'),
      ));
    }
    final totals = speciesTotals(def, setup, e);
    num units = 0;
    for (final t in totals) {
      units += t.units;
      out.add(KeyedSubtree(
        key: Key('eod-sp-${t.species}'),
        child: line(def.shortName(t.species), '${oneCount(def, t.species, t.head)} · carcasses condemned ${t.carcasses} · offal condemned ${t.offal}'),
      ));
    }
    if (totals.isNotEmpty) {
      out.add(KeyedSubtree(
          key: const Key('eod-units'), child: line('Schedule $sched legal unit sum', '${fmtNum(units)} ${unitWord(round2(units))} (this abattoir, today)')));
    }
    final stun = e.rows(kStun);
    final over = stun.where((r) => stunOver((r.data['seconds'] as num?) ?? 0, def)).length;
    final bleed = e.rows(kBleed);
    final flagged = bleed.where((r) => bleedBelow(r.species, (r.data['value'] as num?) ?? 0, def)).length;
    out.add(KeyedSubtree(
        key: const Key('eod-sb'),
        child: line('Stun-to-bleed', '${stun.length} sample${stun.length == 1 ? '' : 's'}, $over over the limit', color: over > 0 ? c.no : null)));
    out.add(line('Bleeding', '${bleed.length} sample${bleed.length == 1 ? '' : 's'}, $flagged flagged', color: flagged > 0 ? c.no : null));
    final det = e.rows(kDetained);
    final open = det.where((r) => !vetStateOf(ctl, r.slot).decided).length;
    out.add(KeyedSubtree(key: const Key('eod-det'), child: line('Detained for the vet', '${det.length} in all, $open still waiting for the vet')));
    final pn = e.notifiable;
    if (pn != null) out.add(line('Notifiable disease (Production)', answerText(pn), color: pn['status'] == 'none' ? null : c.no));
    return out;
  }
}
