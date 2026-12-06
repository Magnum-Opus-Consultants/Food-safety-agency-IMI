// The Morning report as an A4 PDF (tester, 29 Nov 2026: "Can there be an option for pdf download"): the same content as the Morning
// report preview (the abattoir, the day, the decision, every answer with the ones not in order in red) and the non-conformances
// raised that day. Made on the phone, offline; Android's own "Save as PDF" (download) or share sheet sends it on. Nothing is sent
// by the app itself.
import 'dart:typed_data';

import 'package:flutter/services.dart' show rootBundle;
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import 'day_controller.dart';
import 'widgets/raised_today.dart' show raisedToday;
import 'words.dart';

const _green = PdfColor.fromInt(0xFF0F5C4A);
const _greenSoft = PdfColor.fromInt(0xFFE7F5EC);
const _ink = PdfColor.fromInt(0xFF18212B);
const _muted = PdfColor.fromInt(0xFF5C6B7A);
const _line = PdfColor.fromInt(0xFFD7DEE5);
const _red = PdfColor.fromInt(0xFFB42318);
const _redSoft = PdfColor.fromInt(0xFFFDECEA);
const _amber = PdfColor.fromInt(0xFFB54708);
const _amberSoft = PdfColor.fromInt(0xFFFFF4E5);

/// The file name: IMI-Morning-report-PR-ALPHA-2026-11-29.pdf (only letters, digits and dashes).
String morningPdfName(DayController ctl) {
  final code = ctl.view.abattoirCode.isEmpty ? 'abattoir' : ctl.view.abattoirCode;
  final safe = '$code-${ctl.rec?.date ?? ''}'.replaceAll(RegExp(r'[^A-Za-z0-9-]+'), '-');
  return 'IMI-Morning-report-$safe.pdf';
}

String _saTime(DateTime t) {
  final s = t.toUtc().add(const Duration(hours: 2));
  String two(int n) => n.toString().padLeft(2, '0');
  return '${s.year}-${two(s.month)}-${two(s.day)} ${two(s.hour)}:${two(s.minute)}';
}

Future<Uint8List> morningReportPdf(DayController ctl, {DateTime? now}) async {
  final regular = pw.Font.ttf(await rootBundle.load('assets/fonts/Poppins-Regular.ttf'));
  final bold = pw.Font.ttf(await rootBundle.load('assets/fonts/Poppins-Bold.ttf'));
  final form = ctl.form!;
  final v = ctl.view;
  final latest = v.latest;
  final place = v.abattoirName.isEmpty ? v.abattoirCode : '${v.abattoirCode} · ${v.abattoirName}';
  final day = '${ctl.rec!.date}${v.shift.isNotEmpty ? ' · ${v.shift}' : ''}';

  pw.Widget text(String s, {double size = 10, PdfColor color = _ink, bool strong = false}) =>
      pw.Text(s, style: pw.TextStyle(fontSize: size, color: color, fontWeight: strong ? pw.FontWeight.bold : pw.FontWeight.normal));

  // The decision box.
  final pw.Widget decision;
  if (latest == null) {
    decision = _box(_amberSoft, _amber, 'No decision recorded yet.');
  } else {
    final may = v.latestMay == true;
    final reasons = (latest['reasons'] ?? '').toString();
    decision = _box(may ? _greenSoft : _redSoft, may ? _green : _red,
        '${may ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} at ${hhmm(latest['at'])}'
        '${reasons.isNotEmpty ? '. Reasons: $reasons' : ''}${v.stale ? ' (out of date: the inspection changed after it)' : ''}');
  }

  // Every section and answer, as the preview shows them.
  final body = <pw.Widget>[];
  for (final s in form.sections(form.morningItems)) {
    final rows = <pw.TableRow>[];
    for (final i in s.items) {
      final slots = i.perChiller ? List.generate(v.chillers, (n) => n + 1) : (v.slotsOf(i.key).isEmpty ? [1] : v.slotsOf(i.key));
      for (final n in slots) {
        final key = '${i.key}#$n';
        final value = v.value(key);
        final level = ctl.findings.worst([key], answered: value != null);
        final bad = level == 'fail';
        rows.add(pw.TableRow(
          decoration: pw.BoxDecoration(color: bad ? _redSoft : null, border: const pw.Border(bottom: pw.BorderSide(color: _line, width: 0.6))),
          children: [
            pw.Padding(padding: const pw.EdgeInsets.symmetric(vertical: 5, horizontal: 6), child: text(displayLine(answerName(form.raw, key)))),
            pw.Padding(
              padding: const pw.EdgeInsets.symmetric(vertical: 5, horizontal: 6),
              child: pw.Align(
                alignment: pw.Alignment.centerRight,
                child: text(answerText(value), strong: true, color: value == null ? _muted : (bad ? _red : _ink)),
              ),
            ),
          ],
        ));
      }
    }
    body
      ..add(pw.SizedBox(height: 12))
      ..add(text(s.name, size: 12, color: _green, strong: true))
      ..add(pw.SizedBox(height: 4))
      ..add(pw.Table(columnWidths: const {0: pw.FlexColumnWidth(3), 1: pw.FlexColumnWidth(2)}, children: rows));
  }

  // The non-conformances raised that day.
  final ncs = raisedToday(ctl);
  body
    ..add(pw.SizedBox(height: 14))
    ..add(text('Non-conformances raised today (${ncs.length})', size: 12, color: _green, strong: true))
    ..add(pw.SizedBox(height: 4));
  if (ncs.isEmpty) body.add(text('None.', color: _muted));
  for (final n in ncs) {
    final level = (n['level'] ?? '').toString();
    final car = (n['car_number'] ?? 'waiting for its CAR number').toString();
    final area = (n['area'] ?? '').toString();
    final imm = (n['immediate_action'] ?? '').toString().trim();
    body.add(pw.Container(
      margin: const pw.EdgeInsets.only(bottom: 4),
      padding: const pw.EdgeInsets.all(6),
      decoration: pw.BoxDecoration(border: pw.Border.all(color: _line, width: 0.6), borderRadius: pw.BorderRadius.circular(4)),
      child: pw.Column(crossAxisAlignment: pw.CrossAxisAlignment.start, children: [
        text('$level · $car', strong: true, color: level == 'Critical' ? _red : _ink),
        text('${area.isNotEmpty ? '$area: ' : ''}${n['description'] ?? ''}'),
        if (imm.isNotEmpty) text('Immediate action: $imm', color: _muted),
      ]),
    ));
  }

  final doc = pw.Document(title: 'Morning report $place $day', author: 'IMI Inspector', theme: pw.ThemeData.withFont(base: regular, bold: bold));
  doc.addPage(pw.MultiPage(
    pageFormat: PdfPageFormat.a4,
    margin: const pw.EdgeInsets.fromLTRB(36, 32, 36, 36),
    header: (c) => c.pageNumber == 1
        ? pw.Column(crossAxisAlignment: pw.CrossAxisAlignment.stretch, children: [
            pw.Container(
              padding: const pw.EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              color: _green,
              child: pw.Text('Food Safety Agency · IMI · Morning report',
                  style: pw.TextStyle(color: PdfColors.white, fontSize: 12, fontWeight: pw.FontWeight.bold)),
            ),
            pw.SizedBox(height: 10),
            text(place, size: 16, strong: true),
            text(day, size: 11),
            text('${form.title}${form.version != null ? ' (version ${form.version})' : ''}', color: _muted),
            pw.SizedBox(height: 8),
            decision,
          ])
        : text('Morning report · $place · $day', color: _muted),
    footer: (c) => pw.Row(children: [
      text('Made with IMI Inspector on ${_saTime(now ?? DateTime.now())} (South African time)', size: 8, color: _muted),
      pw.Spacer(),
      text('Page ${c.pageNumber} of ${c.pagesCount}', size: 8, color: _muted),
    ]),
    build: (c) => body,
  ));
  return doc.save();
}

pw.Widget _box(PdfColor bg, PdfColor fg, String s) => pw.Container(
      padding: const pw.EdgeInsets.all(8),
      decoration: pw.BoxDecoration(color: bg, borderRadius: pw.BorderRadius.circular(4)),
      child: pw.Text(s, style: pw.TextStyle(color: fg, fontSize: 11, fontWeight: pw.FontWeight.bold)),
    );
