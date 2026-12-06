// PRODUCTION: the decision's instruction, then whatever Production items the day's form definition carries; a short note when it
// has none (Production is not in the pilot).
import 'package:material_ui/material_ui.dart';

import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../words.dart';
import 'morning_items.dart';
import 'nc_sheet.dart';

const instructionText = 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.';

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
        final form = ctl.form;
        final items = form?.productionItems ?? const [];
        return ImiScaffold(
          title: 'Production · ${v.abattoirCode}',
          actions: const [SyncChip()],
          body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (!ctl.closed)
              Align(alignment: Alignment.centerLeft, child: NcButton(onPressed: () => showNcSheet(context, ctl, from: 'production'))),
            const SizedBox(height: 8),
            if (locked)
              Notice(NoticeKind.stop,
                  key: const Key('prod-instruction'),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Text(instructionText, style: TextStyle(fontWeight: FontWeight.w800)),
                    Text('Decision of ${hhmm(v.latest?['at'])}. ${(v.latest?['reasons'] ?? '').toString().isNotEmpty ? 'Reasons: ${v.latest!['reasons']}' : ''}',
                        style: const TextStyle(fontWeight: FontWeight.w500)),
                    const Text('Recording is locked. You can still raise a non-conformance, and record the resolution and a new decision in Morning.',
                        style: TextStyle(fontWeight: FontWeight.w500)),
                  ]))
            else if (may == null)
              const Notice(NoticeKind.warn,
                  key: Key('prod-nodecision'),
                  text: 'No morning decision yet. Slaughter may only commence after the decision in Morning.')
            else if (v.stale)
              const Notice(NoticeKind.alert, text: 'The morning inspection changed after the decision. Record the decision again in Morning.'),
            if (ctl.closed) const Notice(NoticeKind.ok, icon: Icons.lock_outline, text: 'This day is submitted. Shown read-only.'),
            if (items.isEmpty)
              ImiCard(
                key: const Key('prod-placeholder'),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Icon(Icons.construction_outlined, color: context.c.muted),
                    const SizedBox(width: 8),
                    Expanded(
                        child: Text('Production recording comes in a later version',
                            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16, color: context.c.ink))),
                  ]),
                  const SizedBox(height: 6),
                  const Small('Counts, condemnations, stun-to-bleed and bleeding times and checks are not part of the pilot. '
                      'You can still raise a non-conformance here.'),
                ]),
              )
            else
              IgnorePointer(
                ignoring: locked,
                child: Opacity(
                  opacity: locked ? 0.5 : 1,
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    for (final s in form!.sections(items)) ...[SectionTitle(s.name), SectionView(ctl: ctl, section: s)],
                  ]),
                ),
              ),
          ]),
        );
      },
    );
  }
}
