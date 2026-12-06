// The CARs of this day (read from ImiServices.cars). Issuing, replies and checks come with the CAR screens of a later version.
import 'package:material_ui/material_ui.dart';

import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/raised_today.dart';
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
        // This day's non-conformances (FSA's CARs and, with no signal yet, those raised on this phone), then the CARs of earlier days
        // still followed up, under their own heading (they are not today's).
        final cars = raisedToday(ctl);
        final earlier = ctl.cars.where((x) => x['follow_up'] == true).toList();
        final c = context.c;
        return ImiScaffold(
          title: ctl.rec?.date == todaySa() ? "Today's CARs" : 'CARs of this day',
          maxWidth: ImiSize.maxWide,
          actions: const [SyncChip()],
          body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (!ctl.closed) Align(alignment: Alignment.centerLeft, child: NcButton(onPressed: () => showNcSheet(context, ctl, from: 'cars'))),
            const SizedBox(height: 8),
            if (cars.isEmpty && earlier.isEmpty)
              const Notice(NoticeKind.note,
                  key: Key('cars-empty'),
                  text: 'No CARs yet. A CAR shows here once a non-conformance is raised; FSA gives it its number.'),
            _grid(context, cars, c),
            if (earlier.isNotEmpty) ...[
              SectionTitle('From earlier days, still being followed up (${earlier.length})'),
              _grid(context, earlier, c),
            ],
          ]),
        );
      },
    );
  }

  /// One card per CAR; two per row, of equal height, on a wide screen.
  Widget _grid(BuildContext context, List<Map<String, dynamic>> cars, ImiColors c) => LayoutBuilder(builder: (context, box) {
        if (box.maxWidth < 900) {
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [for (final car in cars) _carCard(context, car, c)]);
        }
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
      });

  Widget _carCard(BuildContext context, Map<String, dynamic> car, ImiColors c) {
    final level = (car['level'] ?? '').toString();
    final col = level == 'Critical' ? c.no : (level == 'Major' ? c.warn : c.brand);
    final soft = level == 'Critical' ? c.noSoft : (level == 'Major' ? c.warnSoft : c.brandSoft);
    final flags = ((car['flag_texts'] as List?) ?? const []).map((e) => e.toString()).toList();
    return ImiCard(
      key: Key('car-${car['car_number'] ?? car['nc_id'] ?? car['nc_message_id'] ?? car['message_id']}'), // not yet numbered: this phone's message id
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
              child: Text((car['car_number'] ?? 'Waiting for its CAR number').toString(),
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
