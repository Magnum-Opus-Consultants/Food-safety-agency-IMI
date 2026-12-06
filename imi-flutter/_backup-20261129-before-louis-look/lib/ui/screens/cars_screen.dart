// The CARs of this day (read from ImiServices.cars). Issuing, replies and checks come with the CAR screens of a later version.
import 'package:material_ui/material_ui.dart';

import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../words.dart';
import 'nc_sheet.dart';

class CarsScreen extends StatefulWidget {
  final DayController ctl;
  const CarsScreen({super.key, required this.ctl});
  @override
  State<CarsScreen> createState() => _CarsScreenState();
}

class _CarsScreenState extends State<CarsScreen> {
  @override
  void initState() {
    super.initState();
    widget.ctl.refreshCars().then((_) {
      if (mounted) setState(() {});
    });
  }

  @override
  Widget build(BuildContext context) {
    final ctl = widget.ctl;
    return OnstageListenableBuilder(
      listenable: ctl,
      builder: (context, _) {
        final cars = ctl.cars;
        final c = context.c;
        return ImiScaffold(
          title: ctl.rec?.date == todaySa() ? "Today's CARs" : 'CARs of this day',
          maxWidth: ImiSize.maxWide,
          actions: const [SyncChip()],
          body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (!ctl.closed) Align(alignment: Alignment.centerLeft, child: NcButton(onPressed: () => showNcSheet(context, ctl, from: 'cars'))),
            const SizedBox(height: 8),
            if (cars.isEmpty)
              const Notice(NoticeKind.note,
                  key: Key('cars-empty'),
                  text: 'No CARs yet. A CAR shows here once a non-conformance is raised; FSA gives it its number.'),
            LayoutBuilder(builder: (context, box) {
              final cols = box.maxWidth >= 900 ? 2 : 1;
              if (cols == 1) {
                return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [for (final car in cars) _carCard(context, car, c)]);
              }
              // Two per row, of equal height.
              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                for (var i = 0; i < cars.length; i += 2)
                  IntrinsicHeight(
                    child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      Expanded(child: _carCard(context, cars[i], c)),
                      const SizedBox(width: 12),
                      Expanded(child: i + 1 < cars.length ? _carCard(context, cars[i + 1], c) : const SizedBox.shrink()),
                    ]),
                  ),
              ]);
            }),
          ]),
        );
      },
    );
  }

  Widget _carCard(BuildContext context, Map<String, dynamic> car, ImiColors c) {
    final level = (car['level'] ?? '').toString();
    final col = level == 'Critical' ? c.no : (level == 'Major' ? c.warn : c.brand);
    final soft = level == 'Critical' ? c.noSoft : (level == 'Major' ? c.warnSoft : c.brandSoft);
    final flags = ((car['flag_texts'] as List?) ?? const []).map((e) => e.toString()).toList();
    return ImiCard(
      key: Key('car-${car['car_number'] ?? car['nc_id'] ?? car['nc_message_id']}'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
              child: Text((car['car_number'] ?? 'CAR number not received yet').toString(),
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: c.ink))),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
            decoration: BoxDecoration(color: soft, borderRadius: BorderRadius.circular(99), border: Border.all(color: c.line)),
            child: Text(level, style: TextStyle(color: col, fontSize: minText, fontWeight: FontWeight.w700)),
          ),
        ]),
        const SizedBox(height: 6),
        Text('${car['area'] ?? ''}${car['area'] != null ? ': ' : ''}${car['description'] ?? ''}'),
        const SizedBox(height: 6),
        Small([
          if (car['recipient_type_label'] != null) 'To the ${car['recipient_type_label']}',
          'Due ${car['round_due_on'] ?? car['due_on'] ?? 'not set'}',
          'Status: ${car['status_text'] ?? car['status'] ?? 'raised'}',
        ].join(' · ')),
        if (car['critical_open'] == true)
          const Notice(NoticeKind.alert, text: 'Critical, still open. It does not stop the line by itself.'),
        if (flags.isNotEmpty) Notice(NoticeKind.warn, text: flags.join('; ')),
      ]),
    );
  }
}
