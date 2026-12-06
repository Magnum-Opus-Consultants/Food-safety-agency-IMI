// The design system's building blocks: page frame, big buttons, yes/no, pick chips, notices, limited text boxes, sync chip.
import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../app_services.dart';
import '../theme/tokens.dart';
import '../words.dart';

/// The top bar of Louis's mock-up: the dark green bar with the title in white. 48 high on a short screen (a phone on its side).
PreferredSizeWidget imiAppBar(BuildContext context,
    {required String title, List<Widget> actions = const [], bool showBack = true, Key? titleKey}) {
  return AppBar(
    title: Text(title, key: titleKey, maxLines: 1, overflow: TextOverflow.ellipsis),
    actions: [...actions, const SizedBox(width: 12)],
    automaticallyImplyLeading: showBack,
    toolbarHeight: context.short ? 48 : 56,
  );
}

/// The person's choice for the permanent (tablet) sidebar: true = the icon rail, false = the full sidebar, null = automatic
/// (full from [ImiSize.sidebarRoomy] wide, the rail below it). Shared by every screen so the choice holds as you move around.
final ValueNotifier<bool?> imiSidebarChoice = ValueNotifier<bool?>(null);

/// Whether the permanent sidebar is the rail at this window width.
bool imiSidebarCollapsedAt(double windowWidth) => imiSidebarChoice.value ?? windowWidth < ImiSize.sidebarRoomy;

/// Every screen: flat header, content top-aligned and held to a readable width on a tablet (cards never run edge to edge).
/// Every screen starts from the same left edge: a frame of [ImiSize.maxWide] centred, the content ([maxWidth]) at its left.
class ImiScaffold extends StatelessWidget {
  final String title;
  final Widget body;
  final List<Widget> actions;
  final bool scroll;
  final double maxWidth;
  final Widget? bottom;
  final bool showBack;

  /// The sidebar (top-level screens only): a hamburger drawer on a phone, a permanent sidebar on a tablet ([ImiThemeX.wide]).
  final Widget? sidebar;
  const ImiScaffold({
    super.key,
    required this.title,
    required this.body,
    this.actions = const [],
    this.scroll = true,
    this.maxWidth = ImiSize.maxContent,
    this.bottom,
    this.showBack = true,
    this.sidebar,
  });

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final width = MediaQuery.sizeOf(context).width;
    final pad = width < 400 ? 12.0 : 16.0;
    final content = Align(
      alignment: Alignment.topCenter,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: ImiSize.maxWide),
        child: Align(
          alignment: AlignmentDirectional.topStart,
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: maxWidth),
            child: scroll
                ? SingleChildScrollView(padding: EdgeInsets.fromLTRB(pad, 18, pad, 32), child: body)
                : Padding(padding: EdgeInsets.fromLTRB(pad, 16, pad, 0), child: body),
          ),
        ),
      ),
    );
    final permanent = sidebar != null && context.wide;
    return Scaffold(
      appBar: imiAppBar(context, title: title, actions: actions, showBack: sidebar != null ? !permanent : showBack),
      drawer: sidebar != null && !permanent ? sidebar : null,
      body: SafeArea(
        top: false,
        child: permanent
            ? Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                // Full sidebar (288) or the slim icon rail (76). The sidebar picks its layout from the width it is given, so
                // nothing overflows while this animates.
                ValueListenableBuilder<bool?>(
                  valueListenable: imiSidebarChoice,
                  builder: (context, _, _) => AnimatedContainer(
                    duration: const Duration(milliseconds: 180),
                    curve: Curves.easeOut,
                    width: imiSidebarCollapsedAt(width) ? ImiSize.sidebarRail : ImiSize.sidebarFull,
                    child: ClipRect(child: sidebar),
                  ),
                ),
                VerticalDivider(width: 1, color: c.line),
                Expanded(child: content),
              ])
            : content,
      ),
      bottomNavigationBar: bottom,
    );
  }
}

/// Places [child] at the start (or [alignment]) of the room it is given, at its own size: in a stretching column it no longer
/// stretches; in a Row or a Wrap it takes only its own width.
Widget atStart(Widget child, {AlignmentGeometry alignment = AlignmentDirectional.centerStart}) =>
    Align(alignment: alignment, widthFactor: 1, heightFactor: 1, child: child);

/// A label that carries a tick when chosen (not only a colour). The tick is drawn as an icon (Poppins has no check mark glyph);
/// the character stays in the text, invisible, so screen readers and finders still read it ("✓ Yes").
class TickLabel extends StatelessWidget {
  final String label;
  final bool on;
  final TextAlign textAlign;
  final int? maxLines;
  const TickLabel(this.label, {super.key, required this.on, this.textAlign = TextAlign.center, this.maxLines});
  @override
  Widget build(BuildContext context) {
    if (!on) return Text(label, textAlign: textAlign, maxLines: maxLines);
    return Row(mainAxisSize: MainAxisSize.min, children: [
      const Icon(Icons.check, size: 18),
      Flexible(
        child: Text.rich(
          TextSpan(children: [
            const TextSpan(text: '✓', style: TextStyle(fontSize: 0.01, color: Color(0x00000000))),
            TextSpan(text: ' $label'),
          ]),
          textAlign: textAlign,
          maxLines: maxLines,
        ),
      ),
    ]);
  }
}

enum BtnKind { primary, ghost, danger, success }

/// The primary button (48 high), optionally with a smaller second line.
/// [expand]: null (the default) = the full width below [ImiSize.compact] of room, else its natural width (200 to 360) at the end of
/// the row; true = always the full width it is given; false = always its natural width (the caller places it).
class BigButton extends StatelessWidget {
  final String label;
  final String? sub;
  final VoidCallback? onPressed;
  final BtnKind kind;
  final IconData? icon;
  final double height;
  final bool? expand;
  const BigButton(this.label,
      {super.key, this.sub, this.onPressed, this.kind = BtnKind.primary, this.icon, this.height = ImiSize.button, this.expand});

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final (bg, fg, pressed) = switch (kind) {
      BtnKind.primary => (c.brandFill, c.brandInk, c.brandPressed),
      BtnKind.ghost => (c.chip, c.ink, c.line),
      BtnKind.danger => (c.noFill, Colors.white, const Color(0xFF8F1C13)),
      BtnKind.success => (c.brandFill, c.brandInk, c.brandPressed),
    };
    Widget button(bool full) => ConstrainedBox(
          constraints: BoxConstraints(minHeight: height),
          child: FilledButton(
            onPressed: onPressed,
            style: ButtonStyle(
              backgroundColor: WidgetStateProperty.resolveWith((s) {
                if (s.contains(WidgetState.disabled)) return c.chip;
                if (s.contains(WidgetState.pressed)) return pressed;
                return bg;
              }),
              foregroundColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.disabled) ? c.muted : fg),
              side: WidgetStateProperty.resolveWith(
                  (s) => s.contains(WidgetState.disabled) ? BorderSide(color: c.line) : BorderSide.none),
              padding: const WidgetStatePropertyAll(EdgeInsets.symmetric(horizontal: 20, vertical: 10)),
              shape: WidgetStatePropertyAll(RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radiusBig))),
            ),
            child: Row(mainAxisSize: full ? MainAxisSize.max : MainAxisSize.min, mainAxisAlignment: MainAxisAlignment.center, children: [
              if (icon != null) ...[Icon(icon, size: 20), const SizedBox(width: 8)],
              Flexible(
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Text(label, textAlign: TextAlign.center, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                  if (sub != null)
                    Text(sub!, textAlign: TextAlign.center, style: const TextStyle(fontSize: minText, fontWeight: FontWeight.w500)),
                ]),
              ),
            ]),
          ),
        );
    Widget natural() => ConstrainedBox(
        constraints: const BoxConstraints(minWidth: ImiSize.bigButtonMin, maxWidth: ImiSize.bigButtonMax), child: button(false));
    if (expand == true) return SizedBox(width: double.infinity, child: button(true));
    if (expand == false) return natural();
    return LayoutBuilder(builder: (context, box) {
      if (box.maxWidth < ImiSize.compact) return SizedBox(width: double.infinity, child: button(true));
      return atStart(natural(), alignment: AlignmentDirectional.centerEnd);
    });
  }
}

/// The secondary button: an outline on the plain surface, 44 high. [color] is the text colour; [borderColor] defaults to it.
/// It never stretches by itself (in a stretching column it keeps its width, at the start). [expand] = the full width on a phone
/// (below [ImiSize.compact] of room) only; [fill] = always the full width it is given.
class MidButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool expand;
  final bool fill;
  final Color? color;
  final Color? borderColor;
  final double borderWidth;
  const MidButton(this.label,
      {super.key,
      this.onPressed,
      this.icon,
      this.expand = false,
      this.fill = false,
      this.color,
      this.borderColor,
      this.borderWidth = 2});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final col = color ?? c.brand;
    final edge = borderColor ?? col;
    // As the mock-up's ".mid" and ".ncbtn": a 2 px border on the pale tint of its own colour.
    final tint = onPressed == null ? c.surface : (col == c.no ? c.noSoft : (col == c.brand ? c.brandSoft : c.surface));
    Widget b(bool full) => OutlinedButton(
          onPressed: onPressed,
          style: OutlinedButton.styleFrom(
            minimumSize: const Size(ImiSize.touch, ImiSize.mid),
            backgroundColor: tint,
            foregroundColor: col,
            disabledForegroundColor: c.muted,
            side: BorderSide(color: onPressed == null ? c.line : edge, width: borderWidth),
            textStyle: const TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w700),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
            padding: const EdgeInsets.symmetric(horizontal: 14),
          ),
          child: Row(mainAxisSize: full ? MainAxisSize.max : MainAxisSize.min, mainAxisAlignment: MainAxisAlignment.center, children: [
            if (icon != null) ...[Icon(icon, size: 20), const SizedBox(width: 8)],
            Flexible(child: Text(label, textAlign: TextAlign.center)),
          ]),
        );
    if (fill) return SizedBox(width: double.infinity, child: b(true));
    if (!expand) return atStart(b(false));
    return LayoutBuilder(
        builder: (context, box) =>
            box.maxWidth < ImiSize.compact ? SizedBox(width: double.infinity, child: b(true)) : atStart(b(false)));
  }
}

/// "Raise non-conformance": one style everywhere, outlined with a 2 px logo-red border. [short] gives "Raise NC" for a narrow app
/// bar; [iconOnly] gives the icon alone (with the full words as its tooltip) for the narrowest phones.
class NcButton extends StatelessWidget {
  final VoidCallback? onPressed;
  final bool wide;
  final bool short;
  final bool iconOnly;
  final bool fill;
  const NcButton({super.key, this.onPressed, this.wide = false, this.short = false, this.iconOnly = false, this.fill = false});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    if (iconOnly) {
      return Tooltip(
        message: 'Raise non-conformance',
        child: SizedBox(
          width: ImiSize.touch,
          height: ImiSize.mid,
          child: OutlinedButton(
            key: const Key('raise-nc'),
            onPressed: onPressed,
            style: OutlinedButton.styleFrom(
              padding: EdgeInsets.zero,
              minimumSize: const Size(ImiSize.touch, ImiSize.mid),
              foregroundColor: c.no,
              backgroundColor: onPressed == null ? c.surface : c.noSoft,
              side: BorderSide(color: onPressed == null ? c.line : c.noLine, width: 2),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
            ),
            child: const Icon(Icons.report_outlined, size: 22, semanticLabel: 'Raise non-conformance'),
          ),
        ),
      );
    }
    return MidButton(short ? 'Raise NC' : 'Raise non-conformance',
        key: const Key('raise-nc'),
        onPressed: onPressed,
        icon: Icons.report_outlined,
        expand: wide,
        fill: fill,
        color: c.no,
        borderColor: c.noLine,
        borderWidth: 2);
  }
}

/// Yes / No (48 high, the standard touch height), the pair never wider than [maxWidth] and held at the start. The chosen answer is
/// teal when in order and red when it is the item's problem answer, and carries a tick, not only a colour.
class YesNo extends StatelessWidget {
  final String? value;
  final String? badValue; // the answer that is a problem ('no' or 'yes'); null = colour yes teal, no red
  final ValueChanged<String>? onPick;
  final String keyPrefix;
  final double maxWidth;

  /// The words on the two buttons (the design's checks say "OK" / "Not OK").
  final String yesLabel;
  final String noLabel;
  const YesNo(
      {super.key,
      required this.value,
      this.badValue,
      this.onPick,
      required this.keyPrefix,
      this.maxWidth = ImiSize.yesNoMax,
      this.yesLabel = 'Yes',
      this.noLabel = 'No'});

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    Widget one(String v, String label) {
      final on = value == v;
      final bad = badValue != null ? v == badValue : v == 'no';
      final col = bad ? c.no : c.yes;
      final edge = bad ? c.noLine : c.yes;
      final soft = bad ? c.noSoft : c.yesSoft;
      final bg = on ? soft : c.surface;
      return Expanded(
        child: Semantics(
          selected: on,
          button: true,
          child: SizedBox(
            height: ImiSize.yesNo,
            child: OutlinedButton(
              key: Key('$keyPrefix-$v'),
              onPressed: onPick == null ? null : () => onPick!(v),
              style: OutlinedButton.styleFrom(
                backgroundColor: bg,
                disabledBackgroundColor: bg,
                foregroundColor: on ? col : c.ink,
                disabledForegroundColor: on ? col : c.muted,
                side: BorderSide(color: on ? edge : c.line, width: 2),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
                padding: const EdgeInsets.symmetric(horizontal: 8),
                textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 17, fontWeight: FontWeight.w700),
              ),
              child: FittedBox(fit: BoxFit.scaleDown, child: TickLabel(label, on: on, maxLines: 1)),
            ),
          ),
        ),
      );
    }

    return atStart(ConstrainedBox(
      constraints: BoxConstraints(maxWidth: maxWidth),
      child: Row(children: [one('yes', yesLabel), const SizedBox(width: 12), one('no', noLabel)]),
    ));
  }
}

/// A question and its answer control: side by side (the question on the left, the control [controlWidth] wide on the right) when
/// the room is at least [sideBySideFrom] (both grow with the text size); the question above the control otherwise.
class QuestionRow extends StatelessWidget {
  final Widget question;
  final Widget control;
  final double controlWidth;
  final double sideBySideFrom;
  final double gap;
  const QuestionRow(
      {super.key,
      required this.question,
      required this.control,
      this.controlWidth = ImiSize.yesNoBeside,
      this.sideBySideFrom = ImiSize.questionRow,
      this.gap = 8});
  @override
  Widget build(BuildContext context) {
    final ts = context.textScale.clamp(1.0, 1.5);
    return LayoutBuilder(builder: (context, box) {
      if (box.maxWidth >= sideBySideFrom * ts) {
        return Row(children: [
          Expanded(child: question),
          const SizedBox(width: 16),
          SizedBox(width: controlWidth * ts, child: control),
        ]);
      }
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [question, SizedBox(height: gap), control]);
    });
  }
}

/// A row of choices (Fresh / Frozen, levels, areas...). The chosen one carries a tick, not only a colour.
class PickChips extends StatelessWidget {
  final List<String> options;
  final String? selected;
  final ValueChanged<String>? onPick;
  final String keyPrefix;
  final String Function(String)? labelOf;
  final Color? Function(String)? colorOf;
  const PickChips(
      {super.key, required this.options, required this.selected, this.onPick, required this.keyPrefix, this.labelOf, this.colorOf});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Wrap(spacing: 8, runSpacing: 8, children: [
      for (final o in options)
        Builder(builder: (context) {
          final on = selected == o;
          final col = colorOf?.call(o) ?? c.brand;
          final red = col == c.no;
          final soft = red ? c.noSoft : c.brandSoft;
          final edge = red ? c.noLine : col;
          final bg = on ? soft : c.chip;
          return ConstrainedBox(
            constraints: const BoxConstraints(minHeight: ImiSize.mid),
            child: OutlinedButton(
              key: Key('$keyPrefix-$o'),
              onPressed: onPick == null ? null : () => onPick!(o),
              style: OutlinedButton.styleFrom(
                minimumSize: const Size(ImiSize.mid, ImiSize.mid),
                padding: const EdgeInsets.symmetric(horizontal: 14),
                backgroundColor: bg,
                disabledBackgroundColor: bg,
                foregroundColor: on ? col : c.ink,
                disabledForegroundColor: on ? col : c.muted,
                side: BorderSide(color: on ? edge : c.line, width: 2),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(99)), // the mock-up's round pick buttons
                textStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: on ? FontWeight.w700 : FontWeight.w500),
              ),
              child: TickLabel(labelOf?.call(o) ?? o, on: on),
            ),
          );
        }),
    ]);
  }
}

enum NoticeKind { note, alert, ok, live, warn, stop }

class Notice extends StatelessWidget {
  final NoticeKind kind;
  final String? text;
  final Widget? child;
  final IconData? icon;
  const Notice(this.kind, {super.key, this.text, this.child, this.icon});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final (bg, fg, edge) = switch (kind) {
      NoticeKind.note => (c.chip, c.inkSoft, c.line),
      NoticeKind.alert => (c.noSoft, c.no, c.noLine),
      NoticeKind.ok => (c.yesSoft, c.yes, c.yes),
      NoticeKind.live => (c.brandSoft, c.brand, c.brand),
      NoticeKind.warn => (c.warnSoft, c.warn, c.warnLine),
      NoticeKind.stop => (c.noFill, Colors.white, c.noFill),
    };
    // The mock-up's boxes (.note, .alert, .ok, .live, .instr): a tint, no border; a thin line only on the grey note.
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.symmetric(vertical: 6),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: kind == NoticeKind.note ? Border.all(color: edge) : null,
      ),
      child: DefaultTextStyle.merge(
        style: TextStyle(color: fg, fontSize: minText, height: 1.4, fontWeight: kind == NoticeKind.note ? FontWeight.w400 : FontWeight.w600),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (icon != null) ...[Icon(icon, color: fg, size: 20), const SizedBox(width: 10)],
          Expanded(child: child ?? Text(text ?? '')),
        ]),
      ),
    );
  }
}

class ImiCard extends StatelessWidget {
  final Widget child;
  final Color? border;
  final Color? background;
  final EdgeInsets padding;
  const ImiCard({super.key, required this.child, this.border, this.background, this.padding = const EdgeInsets.all(14)});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 12),
      padding: padding,
      decoration: BoxDecoration(
        color: background ?? c.surface,
        borderRadius: BorderRadius.circular(ImiSize.radius),
        border: Border.all(color: border ?? c.line, width: border == null ? 1 : 2),
      ),
      child: child,
    );
  }
}

/// The colours of a rule finding level: (text, tint).
(Color, Color) levelColors(BuildContext context, String level) {
  final c = context.c;
  return switch (level) {
    'fail' => (c.no, c.noSoft),
    'warn' => (c.warn, c.warnSoft),
    'ok' => (c.yes, c.yesSoft),
    _ => (c.muted, c.chip), // missing / none
  };
}

/// The colour of a level's stripe, dot or border (a non-text mark).
Color levelLine(BuildContext context, String level) {
  final c = context.c;
  return switch (level) {
    'fail' => c.noLine,
    'warn' => c.warn,
    'ok' => c.yes,
    'missing' => c.muted,
    _ => c.line,
  };
}

/// The one set of status words.
String levelWord(String level) => switch (level) {
      'fail' => 'Not in order',
      'warn' => 'Check',
      'missing' => 'In progress',
      'ok' => 'Done',
      _ => 'Not started',
    };

/// The mock-up's status pill. [solid] = white on the full colour (its "Locked" badge).
class LevelBadge extends StatelessWidget {
  final String level;
  final String? text;
  final bool solid;
  const LevelBadge(this.level, {super.key, this.text, this.solid = false});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    var (fg, bg) = levelColors(context, level);
    if (solid) (fg, bg) = (Colors.white, level == 'fail' ? c.noFill : levelLine(context, level));
    final quiet = level != 'fail' && level != 'warn' && level != 'ok';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(99),
        border: quiet ? Border.all(color: c.line) : null,
      ),
      child: Text(text ?? levelWord(level), style: TextStyle(color: fg, fontSize: minText, fontWeight: FontWeight.w700)),
    );
  }
}

/// A text box that never takes more than the server takes: what is typed beyond [max] is cut and the box says so.
/// With [onSave] it saves when the box is left or submitted (not on every key), as the web phone does.
class LimitedField extends StatefulWidget {
  final String label;
  final String? initial;
  final int max;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSave;
  final bool enabled;
  final bool multiline;
  final TextInputType? keyboard;
  final String? hint;
  final String? errorText;
  final bool obscure;
  final Key? fieldKey;
  final TextEditingController? controller;

  /// A focus node owned by the caller (e.g. a box with a "−" key beside it that puts the cursor back in the field).
  final FocusNode? focusNode;
  const LimitedField({
    super.key,
    required this.label,
    this.initial,
    required this.max,
    this.onChanged,
    this.onSave,
    this.enabled = true,
    this.multiline = false,
    this.keyboard,
    this.hint,
    this.errorText,
    this.obscure = false,
    this.fieldKey,
    this.controller,
    this.focusNode,
  });
  @override
  State<LimitedField> createState() => _LimitedFieldState();
}

class _LimitedFieldState extends State<LimitedField> {
  late final TextEditingController _t = widget.controller ?? TextEditingController(text: widget.initial ?? '');
  late final FocusNode _focus = widget.focusNode ?? FocusNode();
  String? _cut;
  String _saved = '';

  @override
  void initState() {
    super.initState();
    _saved = _t.text;
    _focus.addListener(() {
      if (!_focus.hasFocus) _save();
    });
  }

  @override
  void didUpdateWidget(LimitedField old) {
    super.didUpdateWidget(old);
    // With a caller's controller the caller shows the new value itself; what was saved still follows it (no second save).
    if (widget.controller != null && widget.initial != old.initial && !_focus.hasFocus) _saved = widget.initial ?? '';
    if (widget.controller == null && widget.initial != old.initial && !_focus.hasFocus && (widget.initial ?? '') != _t.text) {
      _t.text = widget.initial ?? '';
      _saved = _t.text;
    }
  }

  void _save() {
    if (widget.onSave != null && _t.text != _saved) {
      _saved = _t.text;
      widget.onSave!(_t.text);
    }
  }

  void _change(String v) {
    if (tooLong(v, widget.max)) {
      final cut = clip(v, widget.max);
      _t.value = TextEditingValue(text: cut, selection: TextSelection.collapsed(offset: cut.length));
      setState(() => _cut = cutMessage(widget.label, widget.max));
      widget.onChanged?.call(cut);
      return;
    }
    if (_cut != null) setState(() => _cut = null);
    widget.onChanged?.call(v);
  }

  @override
  void dispose() {
    if (widget.focusNode == null) _focus.dispose(); // a caller's focus node is disposed by the caller
    if (widget.controller == null) _t.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        TextField(
          key: widget.fieldKey,
          controller: _t,
          focusNode: _focus,
          enabled: widget.enabled,
          obscureText: widget.obscure,
          keyboardType: widget.keyboard ?? (widget.multiline ? TextInputType.multiline : TextInputType.text),
          minLines: widget.multiline ? 3 : 1,
          maxLines: widget.multiline ? 8 : 1,
          style: const TextStyle(fontSize: 16),
          onChanged: _change,
          onSubmitted: (_) => _save(),
          onTapOutside: (_) => _focus.unfocus(),
          decoration: InputDecoration(labelText: widget.label, hintText: widget.hint, errorText: widget.errorText),
        ),
        if (_cut != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(_cut!, style: TextStyle(color: c.no, fontWeight: FontWeight.w600, fontSize: minText)),
          ),
      ]),
    );
  }
}

/// pending / refused / online, from ImiServices.syncStatus. Tapping it asks for a sync now.
class SyncChip extends StatelessWidget {
  const SyncChip({super.key});
  @override
  Widget build(BuildContext context) {
    final imi = AppServices.of(context).imi;
    return StreamBuilder<SyncStatus>(
      stream: imi.syncStatus,
      initialData: imi.lastSyncStatus,
      builder: (context, snap) {
        final s = snap.data;
        final c = context.c;
        String text;
        Color bg;
        Color fg;
        IconData icon;
        if (s == null) {
          text = 'Connecting…';
          bg = c.chip;
          fg = c.muted;
          icon = Icons.sync;
        } else if (s.refused > 0) {
          text = '${s.refused} not accepted';
          bg = c.noFill;
          fg = Colors.white;
          icon = Icons.error_outline;
        } else if (!s.online) {
          text = s.pending > 0 ? 'No signal: ${s.pending} waiting' : 'No signal';
          bg = c.warnSoft;
          fg = c.warn;
          icon = Icons.cloud_off;
        } else if (s.pending > 0) {
          text = '${s.pending} waiting to send';
          bg = c.warnSoft;
          fg = c.warn;
          icon = Icons.cloud_upload_outlined;
        } else {
          text = 'All sent';
          bg = c.chip;
          fg = c.brand;
          icon = Icons.cloud_done_outlined;
        }
        // On the green top bar the quiet states are the mock-up's see-through pill; the warnings keep their own colours.
        final quiet = s == null || (s.refused == 0 && s.online && s.pending == 0);
        if (quiet) {
          bg = c.brandInk.withValues(alpha: 0.18);
          fg = c.brandInk;
        }
        // On a narrow phone the chip shrinks to its icon (and the waiting count) so the screen title keeps its room.
        final narrow = MediaQuery.sizeOf(context).width < 480;
        final shown = !narrow
            ? text
            : (s == null
                ? ''
                : s.refused > 0
                    ? '${s.refused}'
                    : (s.pending > 0 ? '${s.pending}' : ''));
        return Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4),
          child: Tooltip(
            message: s?.lastError ?? (narrow ? '$text · tap to send now' : 'Tap to send now'),
            child: InkWell(
              key: const Key('sync-chip'),
              borderRadius: BorderRadius.circular(99),
              onTap: () => imi.syncNow().catchError((_) {}),
              child: Container(
                constraints: const BoxConstraints(minHeight: ImiSize.touch),
                alignment: Alignment.center,
                padding: const EdgeInsets.symmetric(horizontal: 4),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                      color: bg,
                      borderRadius: BorderRadius.circular(99),
                      border: Border.all(color: quiet ? c.brandInk.withValues(alpha: 0.5) : c.line)),
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    Icon(icon, size: 16, color: fg),
                    if (shown.isNotEmpty) ...[
                      const SizedBox(width: 6),
                      Text(shown, style: TextStyle(color: fg, fontSize: minText, fontWeight: FontWeight.w600)),
                    ],
                  ]),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

/// A section heading, as the mock-up's plain bold heading.
class SectionTitle extends StatelessWidget {
  final String text;
  final Widget? trailing;
  const SectionTitle(this.text, {super.key, this.trailing});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Padding(
      padding: const EdgeInsets.only(top: 10, bottom: 8),
      child: Row(children: [
        Expanded(child: Text(text, style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: c.ink))),
        ?trailing,
      ]),
    );
  }
}

/// One line of muted helper text.
class Small extends StatelessWidget {
  final String text;
  final Color? color;
  const Small(this.text, {super.key, this.color});
  @override
  Widget build(BuildContext context) =>
      Text(text, style: TextStyle(fontSize: minText, height: 1.4, color: color ?? context.c.muted));
}

/// The Food Safety Agency logo (red and teal only, so it reads on both themes).
class FsaLogo extends StatelessWidget {
  final double width;
  const FsaLogo({super.key, this.width = 168});
  @override
  Widget build(BuildContext context) => ConstrainedBox(
        constraints: BoxConstraints(maxWidth: width),
        child: Image.asset('assets/images/FSA_Logo.png',
            fit: BoxFit.contain, filterQuality: FilterQuality.medium, semanticLabel: 'Food Safety Agency'),
      );
}

/// A [ListenableBuilder] that does not build again while its route is covered by another full screen (Flutter keeps such a route
/// built, offstage, with its tickers off). What changed meanwhile is built once, in the frame the route shows again. Visible output
/// is the same as a ListenableBuilder's; a tap on the Morning no longer rebuilds the Day screen hidden under it.
class OnstageListenableBuilder extends StatefulWidget {
  final Listenable listenable;
  final TransitionBuilder builder;
  final Widget? child;
  const OnstageListenableBuilder({super.key, required this.listenable, required this.builder, this.child});
  @override
  State<OnstageListenableBuilder> createState() => _OnstageListenableBuilderState();
}

class _OnstageListenableBuilderState extends State<OnstageListenableBuilder> {
  Widget? _built;
  bool? _onstage;
  bool _missed = false; // something asked for a build while offstage
  bool _updated = false; // the parent gave a new widget (its builder may show something else)

  @override
  void initState() {
    super.initState();
    widget.listenable.addListener(_changed);
  }

  @override
  void didUpdateWidget(OnstageListenableBuilder old) {
    super.didUpdateWidget(old);
    _updated = true;
    if (old.listenable != widget.listenable) {
      old.listenable.removeListener(_changed);
      widget.listenable.addListener(_changed);
    }
  }

  @override
  void dispose() {
    widget.listenable.removeListener(_changed);
    super.dispose();
  }

  void _changed() {
    _missed = true; // built now, or when the route shows again
    if (_onstage != false) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final on = TickerMode.valuesOf(context).enabled;
    final was = _onstage;
    _onstage = on;
    final built = _built;
    if (built != null && !on) {
      // Covered: the build that comes with being covered changes nothing; any other build asked for meanwhile is remembered.
      if (was == false) _missed = true;
      return built;
    }
    if (built != null && on && was == false && !_missed && !_updated) return built; // shown again, nothing changed meanwhile
    _missed = false;
    _updated = false;
    return _built = widget.builder(context, widget.child);
  }
}

/// Calls [onChanged] when the route of [child] is covered by another full screen (false) or shown again (true). Builds only [child].
class OnstageProbe extends StatefulWidget {
  final ValueChanged<bool> onChanged;
  final Widget child;
  const OnstageProbe({super.key, required this.onChanged, required this.child});
  @override
  State<OnstageProbe> createState() => _OnstageProbeState();
}

class _OnstageProbeState extends State<OnstageProbe> {
  bool? _on;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final on = TickerMode.valuesOf(context).enabled;
    if (on != _on) {
      final first = _on == null;
      _on = on;
      if (!first) widget.onChanged(on);
    }
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
