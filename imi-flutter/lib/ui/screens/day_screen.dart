// The day: three parts Morning / Production / End of day, "Raise non-conformance" and the CARs of the day.
import 'package:material_ui/material_ui.dart';

import '../app_services.dart';
import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/raised_today.dart';
import '../words.dart';
import 'cars_screen.dart';
import 'end_of_day_screen.dart';
import 'morning_screen.dart';
import 'nc_sheet.dart';
import 'production_screen.dart';
import '../../core/perf_counters.dart';

class DayScreen extends StatefulWidget {
  final String recordId;
  const DayScreen({super.key, required this.recordId});
  @override
  State<DayScreen> createState() => _DayScreenState();
}

class _DayScreenState extends State<DayScreen> {
  DayController? _ctl;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_ctl == null) {
      final s = AppServices.of(context);
      _ctl = DayController(imi: s.imi, rules: s.rules, recordId: widget.recordId)..load();
    }
  }

  @override
  void dispose() {
    _ctl?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ctl = _ctl!;
    return OnstageListenableBuilder(
      listenable: ctl,
      builder: (context, _) {
        if (!ctl.ready) {
          return ImiScaffold(
            title: 'Day',
            body: ctl.loadError != null
                ? Notice(NoticeKind.alert, text: 'This day could not be opened: ${plainError(ctl.loadError!)}')
                : const Padding(padding: EdgeInsets.all(48), child: Center(child: CircularProgressIndicator())),
          );
        }
        return DayBody(ctl: ctl);
      },
    );
  }
}

/// Opens a part screen with the shared controller.
Future<void> openPart(BuildContext context, DayController ctl, String part) {
  final Widget w = switch (part) {
    'morning' => MorningScreen(ctl: ctl),
    'production' => ProductionScreen(ctl: ctl),
    'eod' => EndOfDayScreen(ctl: ctl),
    _ => CarsScreen(ctl: ctl),
  };
  return Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
}

class DayBody extends StatelessWidget {
  final DayController ctl;
  const DayBody({super.key, required this.ctl});

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.DayBody'));
    final v = ctl.view;
    final c = context.c;
    final may = v.latestMay;
    // Morning is done only with a current MAY (or a submitted day). A current may NOT is shown as such (red), and as "Check" once
    // it was resolved and waits for a new decision; a decision out of date is "Check".
    final morningState = v.closed
        ? 'done'
        : may == null
            ? (v.started ? 'progress' : 'todo')
            : v.stale
                ? 'check'
                : may
                    ? 'done'
                    : (v.needsResolution ? 'notCommence' : 'check');
    final morningExtra = may == null
        ? null
        : v.stale
            ? 'Decision of ${hhmm(v.latest?['at'])} is out of date. Record it again.'
            : '${may ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} · ${hhmm(v.latest?['at'])}';
    // Production (the design's partState): Locked while "may NOT commence" stands; Done once "Production complete" is recorded;
    // In progress with any production entry; Not started otherwise.
    final prod = ctl.prod;
    final completeAt = (ctl.rec!.data['prodAt'] as Map?)?['prod.complete#1'];
    final prodState = v.prodLocked ? 'locked' : (prod.complete ? 'done' : (prod.started ? 'progress' : 'todo'));
    final prodExtra = v.prodLocked
        ? 'Locked: slaughter may NOT commence. Resolve the problem first.'
        : prod.complete
            ? 'Completed${completeAt != null ? ' ${hhmm(completeAt)}' : ''}'
            : may == null
                ? 'No morning decision yet.'
                : null;
    final eodState = v.closed ? 'done' : 'todo';

    final parts = [
      PartButton(
        partKey: 'morning',
        title: 'Morning',
        icon: Icons.wb_sunny_outlined,
        what: 'Pre-operational inspection and ante-mortem, then the decision.',
        extra: morningExtra,
        state: morningState,
        notCommence: may == false && !v.stale && !v.closed,
        onTap: () => openPart(context, ctl, 'morning'),
      ),
      PartButton(
        partKey: 'production',
        title: 'Production',
        icon: Icons.precision_manufacturing_outlined,
        what: 'Counts and condemnations, stun-to-bleed and bleeding times, checks, detained for the vet, notifiable disease.',
        extra: prodExtra,
        state: prodState,
        onTap: () => openPart(context, ctl, 'production'),
      ),
      PartButton(
        partKey: 'eod',
        title: 'End of day',
        icon: Icons.assignment_turned_in_outlined,
        what: 'Summary, other issues, sign and submit.',
        extra: v.closed ? (ctl.closePending ? 'Saved, waiting to send' : 'Submitted${v.closedAt != null ? ' at ${hhmm(v.closedAt)}' : ''}') : null,
        state: eodState,
        onTap: () => openPart(context, ctl, 'eod'),
      ),
    ];
    final ncCount = raisedToday(ctl).length; // this day's (earlier days' follow-ups are listed apart on the CARs screen)
    final carsLabel = ctl.rec!.date == todaySa() ? "Today's CARs" : 'CARs of this day';

    return ImiScaffold(
      title: '${v.abattoirCode.isEmpty ? 'Day' : v.abattoirCode} · ${ctl.rec!.date}',
      maxWidth: ImiSize.maxWide,
      actions: const [SyncChip()],
      body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (v.abattoirName.isNotEmpty || v.shift.isNotEmpty)
          Text([v.abattoirName, v.shift].where((x) => x.isNotEmpty).join(' · '),
              key: const Key('day-line'), style: TextStyle(color: c.ink, fontSize: 17, fontWeight: FontWeight.w700)),
        Small(v.closed ? 'This day is submitted. Tap a part to look at it.' : 'Tap a part to open it. Start with Morning.'),
        const SizedBox(height: 8),
        if (v.closed)
          Notice(NoticeKind.ok,
              icon: Icons.lock_outline,
              text: 'Submitted${v.closedAt != null ? ' at ${hhmm(v.closedAt)}' : ''}. A correction goes through the regional manager.'),
        if (v.holds.isNotEmpty)
          Notice(NoticeKind.stop,
              key: const Key('holds'),
              text: 'Critical non-conformance open (${v.holds.length}). It does not stop the line by itself: '
                  "that is the inspector's and the vet's call."),
        if (v.waiting.isNotEmpty)
          const Notice(NoticeKind.alert,
              text: 'Not yet received by FSA: your "Slaughter MAY commence". Until it is, "Slaughter may NOT commence" stands.'),
        if (ctl.form == null)
          const Notice(NoticeKind.alert, text: 'The form for this day is not on this device yet. Open the app with signal to fetch it.'),
        const SizedBox(height: 4),
        // Side by side when each card gets about 300 (more with larger text) and the window is tall enough; stacked otherwise.
        LayoutBuilder(builder: (context, box) {
          final sideBySide = box.maxWidth >= 300 * 3 * context.textScale.clamp(1.0, 2.0) + 24 &&
              MediaQuery.sizeOf(context).height >= ImiSize.shortHeight;
          if (!sideBySide) {
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              for (final p in parts) Padding(padding: const EdgeInsets.only(bottom: 10), child: p),
            ]);
          }
          return IntrinsicHeight(
            child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              for (var i = 0; i < parts.length; i++) ...[
                if (i > 0) const SizedBox(width: 12),
                Expanded(child: parts[i]),
              ],
            ]),
          );
        }),
        const SizedBox(height: 12),
        LayoutBuilder(builder: (context, box) {
          void nc() => showNcSheet(context, ctl, from: 'day');
          void cars() => openPart(context, ctl, 'cars');
          // A phone: the two share the row, equal widths and heights. Wider: each its own width.
          if (box.maxWidth < ImiSize.compact) {
            return IntrinsicHeight(
              child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Expanded(child: NcButton(fill: true, onPressed: nc)),
                const SizedBox(width: 10),
                Expanded(
                    child: MidButton('$carsLabel ($ncCount)',
                        key: const Key('cars-open'), icon: Icons.assignment_outlined, fill: true, onPressed: cars)),
              ]),
            );
          }
          return Wrap(spacing: 12, runSpacing: 12, children: [
            NcButton(onPressed: nc),
            MidButton('$carsLabel ($ncCount)', key: const Key('cars-open'), icon: Icons.assignment_outlined, onPressed: cars),
          ]);
        }),
        const SizedBox(height: 8),
        const Small('A non-conformance can be raised at any time, from any part.'),
      ]),
    );
  }
}

/// One of the three part cards: icon, title, one line of what it holds, its state.
class PartButton extends StatelessWidget {
  final String partKey, title, what, state;
  final IconData icon;
  final String? extra;
  final bool notCommence;
  final VoidCallback onTap;
  const PartButton(
      {super.key,
      required this.partKey,
      required this.title,
      required this.icon,
      required this.what,
      required this.state,
      this.extra,
      this.notCommence = false,
      required this.onTap});

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final red = state == 'locked' || state == 'notCommence' || notCommence;
    final badge = switch (state) {
      'done' => const LevelBadge('ok', text: 'Done'),
      'progress' => const LevelBadge('warn', text: 'In progress'),
      'check' => const LevelBadge('warn', text: 'Check'),
      'notCommence' => const LevelBadge('fail', text: 'May NOT commence', solid: true),
      'locked' => const LevelBadge('fail', text: 'Locked', solid: true),
      _ => const LevelBadge('none', text: 'Not started'),
    };
    // Louis's ".part" card: a 2 px border and a pale tint in the colour of its state (green to do, green "done", amber in
    // progress, red locked), the title in big capitals, the status pill on the right.
    final (bg, edge, head) = red
        ? (c.noSoft, c.noLine, c.no)
        : switch (state) {
            'done' => (c.yesSoft, c.yes, c.yes),
            'progress' || 'check' => (c.warnSoft, c.warnLine, c.brand),
            _ => (c.brandSoft, c.brand, c.brand),
          };
    return Material(
      color: bg,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radiusPart), side: BorderSide(color: edge, width: 2)),
      child: InkWell(
        key: Key('part-$partKey'),
        borderRadius: BorderRadius.circular(ImiSize.radiusPart),
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 96),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
              // The title with the status pill at the right; the pill moves under the title when the room is short (a small
              // phone, large text), so the words never squeeze into a narrow column.
              Wrap(
                spacing: 10,
                runSpacing: 6,
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(title.toUpperCase(),
                      semanticsLabel: title,
                      style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: 0.66, color: head)),
                  badge,
                ],
              ),
              const SizedBox(height: 4),
              Text(what, style: TextStyle(fontSize: minText, color: c.muted, height: 1.35)),
              if (extra != null) ...[
                const SizedBox(height: 4),
                Text(extra!,
                    key: Key('part-$partKey-extra'),
                    style: TextStyle(fontSize: minText, fontWeight: FontWeight.w700, color: red ? c.no : c.ink)),
              ],
            ]),
          ),
        ),
      ),
    );
  }
}
