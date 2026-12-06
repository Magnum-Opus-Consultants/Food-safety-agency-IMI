// Raise non-conformance: level Minor / Major / Critical, area, category, description, immediate action, and the CAR's fields
// (recipient, observed on, due date, regulation quoted), as the web phone's NcView. A Critical does NOT stop the line by itself.
import 'dart:convert';

import 'package:material_ui/material_ui.dart';

import '../app_services.dart';
import '../day_controller.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/raised_today.dart';
import '../words.dart';

const ncAreas = ['Lairage', 'Slaughter floor', 'Stunning', 'Bleeding', 'Evisceration', 'Carcass wash', 'Chiller', 'Cut-up', 'Dispatch', 'Other'];
const ncCategories = ['Hygiene', 'Temperature', 'Animal welfare', 'Records', 'Equipment', 'Other'];
const recipientTypes = {'abattoir': 'Abattoir', 'supplier': 'Supplier', 'service_provider': 'Service provider', 'fsa_staff': 'FSA staff'};

/// The FSA staff of THIS day's abattoir, each person once (as the web phone's staffChoices: the server flags a person from another
/// abattoir's list as recipient_not_on_list). A person with no abattoir on the list (an older server) is kept.
List<Map<String, dynamic>> staffOfAbattoir(List<Map<String, dynamic>> all, String abattoirId) {
  final seen = <String>{};
  return [
    for (final p in all)
      if ((p['abattoir_id'] == null || p['abattoir_id'].toString() == abattoirId) && seen.add((p['person_id'] ?? '').toString())) p,
  ];
}

/// Opens the sheet: a centred dialog (at most 680 wide) on a tablet, full screen on a short window (a phone on its side, or a short
/// split screen), a bottom sheet on a phone. Every form keeps the field being typed in above the keyboard. Returns the saved
/// non-conformance, or null.
/// [prefill]: {'area', 'category', 'description'} to start the form with (the design's "Raise non-conformance" next to a flagged
/// sample: area, category and a description of what was measured); the inspector can change every one.
Future<Map<String, dynamic>?> showNcSheet(BuildContext context, DayController ctl, {required String from, Map<String, String>? prefill}) {
  if (ctl.closed) {
    ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('This day was submitted. A non-conformance for it goes through the regional manager.')));
    return Future.value(null);
  }
  if (MediaQuery.sizeOf(context).height < 560) {
    // Dialog.fullscreen pads itself by the keyboard (viewInsets), so the form scrolls in what is left.
    return showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => Dialog.fullscreen(child: SafeArea(child: NcForm(ctl: ctl, prefill: prefill))),
    );
  }
  if (context.wide) {
    return showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => Dialog(
        insetPadding: const EdgeInsets.symmetric(horizontal: 32, vertical: 24),
        child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 680, maxHeight: 900), child: NcForm(ctl: ctl, prefill: prefill)),
      ),
    );
  }
  return showModalBottomSheet<Map<String, dynamic>>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
    // The sheet shrinks by the keyboard's height, so the field being typed in stays above it.
    builder: (ctx) => AnimatedPadding(
      duration: const Duration(milliseconds: 120),
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(ctx).bottom),
      child: FractionallySizedBox(heightFactor: 0.95, child: NcForm(ctl: ctl, prefill: prefill)),
    ),
  );
}

/// The day number of a yyyy-mm-dd date (UTC days), or null.
int? _dayNo(String s) {
  final d = DateTime.tryParse(s);
  return d == null ? null : DateTime.utc(d.year, d.month, d.day).millisecondsSinceEpoch ~/ 86400000;
}

/// The warnings shown while typing (never a block), as car.mjs dateWarnings.
List<String> dateWarnings(String observed, String due, String today) {
  final out = <String>[];
  final o = _dayNo(observed), d = _dayNo(due), t = _dayNo(today);
  if (o != null && t != null && o > t) out.add('Observed on is after today: check the date.');
  if (o != null && t != null && o < t - 7) out.add('Observed on is more than 7 days ago: check the date.');
  if (d != null && d < (o ?? t ?? d)) out.add('The due date is before the date observed: check the date.');
  return out;
}

/// How many characters one nc.raise message is over the server's 8 000 (measured with the largest envelope, as limits.mjs).
int messageOverBy(String type, Map<String, dynamic> payload) {
  const u = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
  final m = {
    'base_chain_seq': 2147483647,
    'entered_at': '2026-01-01T00:00:00.000+02:00',
    'form_version_id': u,
    'message_id': u,
    'payload': payload,
    'prev_message_id': u,
    'record_id': u,
    'type': type,
    'urgent': false,
  };
  return textLength(jsonEncode(m)) - 8000;
}

class NcForm extends StatefulWidget {
  final DayController ctl;
  final Map<String, String>? prefill;
  const NcForm({super.key, required this.ctl, this.prefill});
  @override
  State<NcForm> createState() => _NcFormState();
}

class _NcFormState extends State<NcForm> {
  String? _level;
  late String? _area = _pre('area', ncAreas);
  late String? _category = _pre('category', ncCategories);
  late String _desc = clip(widget.prefill?['description'] ?? '', Limits.text);
  String _imm = '', _recipient = '', _clause = '';

  /// A pre-filled area or category, only when it is one of the choices.
  String? _pre(String k, List<String> choices) {
    final v = widget.prefill?[k];
    return v != null && choices.contains(v) ? v : null;
  }
  String _rtype = 'abattoir';
  String? _personId;
  late String _observed = widget.ctl.rec!.date;
  String _due = '';
  bool _dueTouched = false;
  bool _busy = false;
  List<Map<String, dynamic>>? _staff;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_staff == null) {
      AppServices.of(context).imi.fsaStaff().then((l) {
        if (mounted) setState(() => _staff = staffOfAbattoir(l, widget.ctl.rec!.abattoirId));
      }).catchError((_) {
        if (mounted) setState(() => _staff = const []);
      });
    }
  }

  Map<String, dynamic> get _extra {
    final m = <String, dynamic>{'area': _area, 'category': _category, 'recipient_type': _rtype};
    void opt(String k, String v) {
      if (v.trim().isNotEmpty) m[k] = v.trim();
    }

    opt('immediate_action', _imm);
    opt('observed_on', _observed);
    opt('due_on', _due);
    opt('clause', _clause);
    if (!(_rtype == 'fsa_staff' && _personId != null)) opt('recipient', _recipient);
    if (_rtype == 'fsa_staff' && _personId != null) m['recipient_person_id'] = _personId;
    return m;
  }

  bool get _valid =>
      _level != null && _area != null && _category != null && _desc.trim().isNotEmpty && (_level == 'Minor' || _imm.trim().isNotEmpty);

  Future<void> _pickDate(bool due) async {
    final cur = DateTime.tryParse(due ? (_due.isEmpty ? _observed : _due) : _observed) ?? DateTime.now();
    final d = await showDatePicker(
      context: context,
      initialDate: cur,
      firstDate: DateTime(2024),
      lastDate: DateTime(2035),
      helpText: due ? 'Date the CA must be corrected' : 'Observed on',
    );
    if (d == null) return;
    final s = '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    setState(() {
      if (due) {
        _due = s;
        _dueTouched = true;
      } else {
        _observed = s;
      }
    });
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    final r = await widget.ctl.raiseNc(context, level: _level!, description: _desc.trim(), extra: _extra);
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) Navigator.of(context).pop(r);
  }

  /// Something has been entered that closing would lose (a pre-fill alone is not: it is made again with the same button).
  bool get _dirty =>
      _level != null || _area != _pre('area', ncAreas) || _category != _pre('category', ncCategories) ||
      _desc.trim() != clip(widget.prefill?['description'] ?? '', Limits.text).trim() || _imm.trim().isNotEmpty ||
      _recipient.trim().isNotEmpty || _clause.trim().isNotEmpty || _rtype != 'abattoir' || _personId != null || _dueTouched ||
      _observed != widget.ctl.rec!.date;

  /// Close (the X, the device's Back, a tap outside): asks first when something has been entered, so work is never lost by accident.
  Future<void> _close() async {
    if (_busy) return;
    final nav = Navigator.of(context);
    if (!_dirty) {
      nav.pop();
      return;
    }
    final c = context.c;
    final discard = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        key: const Key('nc-discard-dialog'),
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        title: const Text('Discard this non-conformance?'),
        content: const Text('What you entered is not saved.'),
        actions: [
          TextButton(key: const Key('nc-keep'), onPressed: () => Navigator.of(d).pop(false), child: const Text('Keep editing')),
          TextButton(key: const Key('nc-discard'), onPressed: () => Navigator.of(d).pop(true), child: const Text('Discard')),
        ],
      ),
    );
    if (discard == true && mounted) nav.pop();
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: !_dirty && !_busy,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _close();
      },
      child: _form(context),
    );
  }

  Widget _form(BuildContext context) {
    final c = context.c;
    final today = widget.ctl.rec!.date;
    final warns = dateWarnings(_observed, _due, today);
    final over = messageOverBy('nc.raise', {'level': _level, 'description': _desc.trim(), ..._extra});
    Widget label(String t) =>
        Padding(padding: const EdgeInsets.only(top: 14, bottom: 6), child: Text(t, style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)));
    final staffOk = _staff != null && _staff!.isNotEmpty;

    // A compact header: one line of title, the help line only when the window is tall, a line under it (the form scrolls below).
    final tall = MediaQuery.sizeOf(context).height >= 700;
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 4, 4),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Raise non-conformance',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: c.ink)),
              if (tall) const Small('Choose the level, where and what, then describe it.'),
            ]),
          ),
          IconButton(key: const Key('nc-close'), tooltip: 'Close without saving', icon: const Icon(Icons.close), onPressed: _close),
        ]),
      ),
      Divider(height: 1, color: c.line),
      Expanded(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            label('Level'),
            // Three level buttons of at most 160 each, at the start.
            atStart(ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 3 * 160 + 16),
              child: Row(children: [
              for (final l in const ['Minor', 'Major', 'Critical']) ...[
                if (l != 'Minor') const SizedBox(width: 8),
                Expanded(
                  child: SizedBox(
                    height: ImiSize.button,
                    child: OutlinedButton(
                      key: Key('sev-$l'),
                      onPressed: () => setState(() {
                        _level = l;
                        if (!_dueTouched) _due = l == 'Critical' ? today : '';
                      }),
                      style: OutlinedButton.styleFrom(
                        backgroundColor: _level == l ? (l == 'Critical' ? c.noFill : (l == 'Major' ? c.warnFill : c.brandFill)) : c.chip,
                        foregroundColor: _level == l ? Colors.white : c.ink,
                        side: BorderSide(
                            color: _level == l
                                ? (l == 'Critical' ? c.noFill : (l == 'Major' ? c.warnFill : c.brandFill))
                                : (l == 'Critical' ? c.noLine : (l == 'Major' ? c.warn : c.brand)),
                            width: 1.5),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
                        padding: const EdgeInsets.symmetric(horizontal: 6),
                        textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w700),
                      ),
                      // Shrinks rather than wraps on a narrow phone with large text.
                      child: FittedBox(fit: BoxFit.scaleDown, child: TickLabel(l, on: _level == l, maxLines: 1)),
                    ),
                  ),
                ),
              ],
            ]),
            )),
            if (_level != null)
              Notice(
                _level == 'Critical' ? NoticeKind.alert : NoticeKind.note,
                text: _level == 'Critical'
                    ? "The regional manager is told when you save. It does not stop the line by itself: that is the inspector's and the vet's call."
                    : 'Recorded. It does not stop the line.',
              ),
            label('Where'),
            PickChips(keyPrefix: 'area', options: ncAreas, selected: _area, onPick: (a) => setState(() => _area = a)),
            label('What'),
            PickChips(keyPrefix: 'cat', options: ncCategories, selected: _category, onPick: (x) => setState(() => _category = x)),
            const SizedBox(height: 8),
            LimitedField(
              fieldKey: const Key('nc-desc'),
              label: 'Description: what was found',
              initial: _desc,
              max: Limits.text,
              multiline: true,
              onChanged: (v) => setState(() => _desc = v),
            ),
            LimitedField(
              fieldKey: const Key('nc-imm'),
              label: _level == null
                  ? 'Immediate action (required for Major and Critical)'
                  : _level == 'Minor'
                      ? 'Immediate action (optional)'
                      : 'Immediate action (required for $_level)',
              max: Limits.text,
              multiline: true,
              onChanged: (v) => setState(() => _imm = v),
            ),
            const SectionTitle('The CAR'),
            label('Recipient'),
            PickChips(
              keyPrefix: 'rtype',
              options: recipientTypes.keys.toList(),
              selected: _rtype,
              labelOf: (k) => recipientTypes[k]!,
              onPick: (k) => setState(() {
                _rtype = k;
                if (k != 'fsa_staff') _personId = null;
              }),
            ),
            if (_rtype == 'fsa_staff') ...[
              const SizedBox(height: 8),
              if (staffOk)
                DropdownButtonFormField<String?>(
                  key: const Key('nc-staff-pick'),
                  initialValue: _personId,
                  isExpanded: true,
                  itemHeight: 56,
                  decoration: const InputDecoration(labelText: 'FSA staff member of this abattoir'),
                  items: [
                    const DropdownMenuItem<String?>(value: null, child: Text('Not on the list (type below)', overflow: TextOverflow.ellipsis)),
                    for (final p in _staff!)
                      DropdownMenuItem<String?>(
                        value: p['person_id']?.toString(),
                        child: Text('${p['display_name']} (${p['role'] == 'veterinarian' ? 'vet' : (p['role'] ?? '')})'),
                      ),
                  ],
                  onChanged: (v) => setState(() => _personId = v),
                )
              else
                const Notice(NoticeKind.warn,
                    text: 'The FSA staff list for this abattoir is not on this device yet (it comes with signal). '
                        'Type the role or name below: the CAR will not be linked to a person.'),
              if (_personId != null)
                const Padding(padding: EdgeInsets.only(top: 6), child: Small('The CAR is linked to the person picked.')),
            ],
            if (!(_rtype == 'fsa_staff' && _personId != null))
              LimitedField(
                fieldKey: const Key('nc-recipient'),
                label: _rtype == 'abattoir'
                    ? 'Recipient (role or short name, optional)'
                    : (_rtype == 'fsa_staff' ? 'Recipient: role or name' : 'Recipient: organisation and role'),
                max: Limits.recipient,
                onChanged: (v) => setState(() => _recipient = v),
              ),
            const SizedBox(height: 6),
            Wrap(spacing: 12, runSpacing: 8, children: [
              MidButton('Observed on: $_observed', icon: Icons.event, onPressed: () => _pickDate(false)),
              MidButton(_due.isEmpty ? 'Date the CA must be corrected: not set' : 'Correct by: $_due',
                  icon: Icons.event_available, onPressed: () => _pickDate(true)),
            ]),
            LimitedField(label: 'Regulation quoted (optional)', max: Limits.clause, onChanged: (v) => setState(() => _clause = v)),
            if (warns.isNotEmpty) Notice(NoticeKind.warn, text: '${warns.join(' ')} It will be saved as typed and shown to the regional manager.'),
            if (over > 0)
              Notice(NoticeKind.alert, text: 'The description and the immediate action are too long together for one message: shorten them by at least $over characters.'),
            const SizedBox(height: 12),
            BigButton('Save', key: const Key('nc-save'), kind: _level == 'Critical' ? BtnKind.danger : BtnKind.primary,
                onPressed: !_valid || _busy || over > 0 ? null : _save),
            if (!_valid)
              const Padding(
                padding: EdgeInsets.only(top: 6),
                child: Small('Needed: level, where, what, description; immediate action for Major and Critical.'),
              ),
            // The ones already raised today, under the form (as the mock-up's "Raised today").
            const SizedBox(height: 16),
            RaisedToday(ctl: widget.ctl, openCars: false),
          ]),
        ),
      ),
    ]);
  }
}
