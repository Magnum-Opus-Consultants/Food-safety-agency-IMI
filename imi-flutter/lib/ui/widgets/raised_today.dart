// "Non-conformances raised today (n)": the day's non-conformances in one list, as Louis's mock-up shows them under the form ("Raised
// today"), so the inspector can review them at the Morning decision and on the non-conformance sheet. (McAuley, Alpha test of
// 27 Nov 2026: "The app did not allow me to review the NCs".) FSA's CARs with their numbers, and those raised on this phone that FSA
// has not received yet ("waiting for its CAR number").
import 'package:material_ui/material_ui.dart';

import '../day_controller.dart';
import '../screens/cars_screen.dart';
import '../theme/tokens.dart';
import 'common.dart';

/// FSA's CARs of the day (not the follow-ups of earlier days), then the ones raised on this phone that FSA does not have yet.
List<Map<String, dynamic>> raisedToday(DayController ctl) {
  final own = <String, Map<String, dynamic>>{
    for (final n in ctl.view.ncs)
      if (n['refused'] == null && n['mirror'] != true && n['fromServer'] != true && (n['description'] ?? '').toString().trim().isNotEmpty)
        (n['message_id'] ?? '').toString(): n,
  };
  // A CAR keeps FSA's words; what it leaves out (e.g. the immediate action) comes from this phone's own copy of the same message.
  final cars = [
    for (final c in ctl.cars.where((c) => c['follow_up'] != true)) {...?own[c['nc_message_id']?.toString()], ...c},
  ];
  final known = {for (final c in cars) c['nc_message_id']?.toString()};
  return [...cars, ...own.entries.where((e) => !known.contains(e.key)).map((e) => e.value)];
}

class RaisedToday extends StatelessWidget {
  final DayController ctl;

  /// Offer "Open today's CARs" (not on the non-conformance sheet, which is itself over a screen).
  final bool openCars;
  const RaisedToday({super.key, required this.ctl, this.openCars = true});

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final rows = raisedToday(ctl);
    return ImiCard(
      key: const Key('raised-today'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Non-conformances raised today (${rows.length})',
            key: const Key('raised-today-title'), style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16, color: c.ink)),
        if (rows.isEmpty) const Padding(padding: EdgeInsets.only(top: 4), child: Small('None yet.')),
        for (final n in rows) _row(context, n),
        if (openCars && rows.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: MidButton("Open today's CARs",
                key: const Key('raised-today-open'),
                icon: Icons.assignment_outlined,
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => CarsScreen(ctl: ctl)))),
          ),
      ]),
    );
  }

  Widget _row(BuildContext context, Map<String, dynamic> n) {
    final c = context.c;
    final level = (n['level'] ?? '').toString();
    final (fg, bg) = level == 'Critical' ? (c.no, c.noSoft) : (level == 'Major' ? (c.warn, c.warnSoft) : (c.brand, c.brandSoft));
    final car = n['car_number']?.toString();
    final area = (n['area'] ?? '').toString();
    final imm = (n['immediate_action'] ?? '').toString().trim();
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(color: c.chip, borderRadius: BorderRadius.circular(ImiSize.radius)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
            if (level.isNotEmpty)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(99)),
                child: Text(level, style: TextStyle(color: fg, fontSize: minText, fontWeight: FontWeight.w700)),
              ),
            Text(car ?? 'Waiting for its CAR number',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: minText, color: car == null ? c.muted : c.ink)),
          ]),
          const SizedBox(height: 4),
          Text('${area.isNotEmpty ? '$area: ' : ''}${n['description'] ?? ''}', style: TextStyle(color: c.ink, height: 1.35)),
          if (imm.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 2), child: Small('Immediate action: $imm')),
        ]),
      ),
    );
  }
}
