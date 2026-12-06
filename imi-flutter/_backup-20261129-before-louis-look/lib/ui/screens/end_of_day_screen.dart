// END OF DAY: summary, other issues, sign and submit (confirm). A submitted day cannot be changed by the inspector.
import 'package:material_ui/material_ui.dart';

import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/signature_pad.dart';
import '../words.dart';
import 'nc_sheet.dart';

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
    final ncs = ctl.cars.isNotEmpty ? ctl.cars : v.ncs;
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
          if (notif != null) line('Notifiable disease', answerText(notif)),
          line('Non-conformances', ncs.isEmpty ? 'None raised' : ncs.map((n) => '${n['level']}: ${n['description']}').join('\n')),
        ]),
      ),
    ]);
  }
}
