// PRODUCTION (Production build spec, 29 Nov 2026; Louis's design renderProduction): the decision's instruction when "may NOT commence"
// stands (capture locked), the sub-tabs Counts / Stun and bleed / Detained / disease, the open items, and "Production complete".
// Everything is drawn from the production definition kept on the device and the abattoir's set-up (tier, lines).
import 'package:material_ui/material_ui.dart';

import '../../rules/production_rules.dart';
import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../words.dart';
import 'morning_screen.dart' show MorningScreen, decisionTab;
import 'nc_sheet.dart';
import 'production_parts.dart';

const instructionText = 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.';
const instructionNcHint = 'Slaughter has started anyway? Raise a Critical non-conformance.';

class ProductionScreen extends StatelessWidget {
  final DayController ctl;
  const ProductionScreen({super.key, required this.ctl});

  @override
  Widget build(BuildContext context) {
    return OnstageListenableBuilder(
      listenable: ctl,
      builder: (context, _) {
        final v = ctl.view;
        final may = v.latestMay;
        final locked = v.prodLocked;
        final def = ctl.prodDef;
        final e = ctl.prod;
        final ui = ctl.prodUi;
        final ro = ctl.prodReadOnly;
        final refusals = ctl.prodRefusals;

        // The notifiable-disease alert of Production: the question answered suspected/confirmed, or a condemnation on the trigger list.
        final notif = e.notifiable;
        final alerts = <String>[
          if (notif != null && (notif['status'] == 'suspected' || notif['status'] == 'confirmed'))
            '${notif['status'] == 'confirmed' ? 'Confirmed' : 'Suspected'} ${(notif['disease'] ?? '').toString().isEmpty ? '(disease not named yet)' : notif['disease']} (Production)',
          if (def != null)
            for (final r in triggerCondemnations(def, e)) 'Suspected ${r.data['condition']} (Condemnation: ${def.shortName(r.species)}, carcasses)',
        ];

        final issues = ui.showIssues ? ctl.prodIssues : const <String>[];
        final detained = e.rows(kDetained);
        final openDet = detained.where((r) => !vetStateOf(ctl, r.slot).decided).length;
        final completeAt = (ctl.rec?.data['prodAt'] as Map?)?['$kComplete#1'];

        Future<void> complete() async {
          final list = ctl.prodIssues;
          if (list.isNotEmpty) {
            ui.showIssues = true;
            ctl.prodChanged();
            return;
          }
          ui.showIssues = false;
          final ok = await ctl.setProd(context, kComplete, 1, {'done': true},
              done: 'Production complete: saved on this device. It is sent to FSA when there is signal.');
          if (ok && context.mounted) Navigator.of(context).maybePop();
        }

        Widget tabBody() {
          if (def == null) return const SizedBox.shrink();
          return switch (ui.tab) {
            'sb' => ProdStunBleed(ctl: ctl),
            'det' => ProdDetained(ctl: ctl),
            _ => ProdCounts(ctl: ctl),
          };
        }

        return ImiScaffold(
          title: 'Production · ${v.abattoirCode}',
          actions: const [SyncChip()],
          body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (!ctl.closed)
              Align(alignment: Alignment.centerLeft, child: NcButton(onPressed: () => showNcSheet(context, ctl, from: 'production'))),
            const SizedBox(height: 8),
            if (alerts.isNotEmpty)
              Notice(NoticeKind.stop,
                  key: const Key('notif-alert'),
                  text: 'NOTIFIABLE DISEASE: ${alerts.join('; ')}. The regional managers and the IMI manager are alerted.'),
            if (locked)
              Notice(NoticeKind.stop,
                  key: const Key('prod-instruction'),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Text(instructionText, style: TextStyle(fontWeight: FontWeight.w800)),
                    Text('Decision of ${hhmm(v.latest?['at'])}.', style: const TextStyle(fontWeight: FontWeight.w500)),
                    if ((v.latest?['reasons'] ?? '').toString().isNotEmpty)
                      Text('Reasons: ${v.latest!['reasons']}', key: const Key('prod-instr-reasons'), style: const TextStyle(fontWeight: FontWeight.w500)),
                    const Text(
                        'Recording the slaughter is locked (counts, condemnations, stun-to-bleed, bleeding times, the detained list, '
                        'the notifiable disease and Production complete). Still open: Raise non-conformance, the resolution and a new decision '
                        "in Morning, the vet's decision on a carcass already detained, and End of day.",
                        style: TextStyle(fontWeight: FontWeight.w500)),
                    if (!ctl.closed) ...[
                      const SizedBox(height: 8),
                      MidButton('Go to Morning: record what was resolved',
                          key: const Key('instr-resolve'),
                          fill: true,
                          color: context.c.no,
                          borderColor: Colors.white,
                          onPressed: () {
                            ctl.morningSection = decisionTab;
                            Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => MorningScreen(ctl: ctl)));
                          }),
                      const SizedBox(height: 6),
                      const Text(instructionNcHint, key: Key('prod-instr-nc-hint'), style: TextStyle(fontWeight: FontWeight.w800)),
                    ],
                  ]))
            else if (may == null)
              const Notice(NoticeKind.warn,
                  key: Key('prod-nodecision'),
                  text: 'No morning decision yet. Slaughter may only commence after the decision in Morning.')
            else if (v.stale)
              const Notice(NoticeKind.alert, text: 'The morning inspection changed after the decision. Record the decision again in Morning.'),
            if (ctl.closed) const Notice(NoticeKind.ok, icon: Icons.lock_outline, text: 'This day is submitted. Shown read-only.'),
            if (refusals.isNotEmpty)
              Notice(NoticeKind.alert,
                  key: const Key('prod-refused'),
                  icon: Icons.error_outline,
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Not accepted by FSA (${refusals.length})', style: const TextStyle(fontWeight: FontWeight.w800)),
                    for (final n in refusals)
                      Text('• ${(n['sentence'] ?? reasonText[n['reason_code']] ?? n['reason_code'] ?? '').toString()}',
                          style: const TextStyle(fontWeight: FontWeight.w500)),
                  ])),
            if (def == null)
              const Notice(NoticeKind.alert,
                  key: Key('prod-no-definition'),
                  text: 'The production lists (species, conditions, limits) are not on this device yet. Open the app with signal to fetch them.')
            else ...[
              _SubTabs(ctl: ctl),
              const SizedBox(height: 10),
              // Read-only: every capture control is switched off (and the services refuse too), the page stays readable; under the
              // instruction the body is dimmed as the design's .prodlock (opacity .6). Taps still reach the vet's decision (R30).
              Opacity(opacity: locked ? 0.6 : 1, child: tabBody()),
            ],
            if (issues.isNotEmpty)
              Notice(NoticeKind.alert,
                  key: const Key('issues'),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Text('Before you go on:', style: TextStyle(fontWeight: FontWeight.w800)),
                    for (final x in issues) Padding(padding: const EdgeInsets.only(top: 4), child: Text('• $x', style: const TextStyle(fontWeight: FontWeight.w500))),
                  ])),
            if (openDet > 0)
              Notice(NoticeKind.note,
                  key: const Key('det-note'),
                  text: '$openDet carcass${openDet > 1 ? 'es are' : ' is'} still waiting for the vet. That does not block the rest of the record.'),
            if (def != null) ...[
              const SizedBox(height: 8),
              if (e.complete) ...[
                Notice(NoticeKind.ok,
                    key: const Key('prod-completed'),
                    icon: Icons.check_circle_outline,
                    text: 'Production completed${completeAt != null ? ' at ${hhmm(completeAt)}' : ''}.'),
                if (!ro)
                  MidButton('Undo "Production complete"',
                      key: const Key('prod-undo'), onPressed: () => ctl.setProd(context, kComplete, 1, null)),
              ] else
                BigButton('Production complete', key: const Key('prod-done'), icon: Icons.check, onPressed: ro ? null : complete),
            ],
            if (def != null && !ro && !e.complete)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Small(ui.showIssues && issues.isEmpty
                    ? 'Nothing is open: tap "Production complete" again.'
                    : 'The open items, if any, are listed first.', key: const Key('prod-done-hint')),
              ),
          ]),
        );
      },
    );
  }
}

/// The sub-tabs (the design's .subtabs): Counts / Stun and bleed / Detained / disease; a tick on Stun and bleed once both kinds of
/// sample are recorded.
class _SubTabs extends StatelessWidget {
  final DayController ctl;
  const _SubTabs({required this.ctl});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final e = ctl.prod;
    final sbDone = e.rows(kStun).isNotEmpty && e.rows(kBleed).isNotEmpty;
    final tabs = [('counts', 'Counts', false), ('sb', 'Stun and bleed', sbDone), ('det', 'Detained / disease', false)];
    // All three always in sight: they wrap onto a second row on a narrow phone rather than scroll away.
    return Wrap(
      key: const Key('p-tabs'),
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final (k, label, ok) in tabs)
          Material(
              color: ctl.prodUi.tab == k ? c.brandSoft : c.chip,
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(ImiSize.radius),
                  side: BorderSide(color: ctl.prodUi.tab == k ? c.brand : c.line, width: 2)),
              child: InkWell(
                key: Key('psec-$k'),
                borderRadius: BorderRadius.circular(ImiSize.radius),
                onTap: () {
                  ctl.prodUi.tab = k;
                  ctl.prodChanged();
                },
                child: Container(
                  constraints: const BoxConstraints(minHeight: ImiSize.touch),
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                  child: DefaultTextStyle.merge(
                    style: TextStyle(
                        fontSize: minText, fontWeight: FontWeight.w700, color: ctl.prodUi.tab == k ? c.brand : c.ink),
                    child: IconTheme.merge(
                        data: IconThemeData(color: ctl.prodUi.tab == k ? c.brand : c.ink),
                        child: Row(mainAxisSize: MainAxisSize.min, children: [Flexible(child: TickLabel(label, on: ok))])),
                  ),
                ),
              ),
            ),
      ],
    );
  }
}
