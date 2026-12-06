// Design tokens: Louis's own phone design (his mock-up "IMI phone - three-part day (12 Nov 2026).html", the same one the web
// inspector page follows), light and dark, and the Material 3 theme built from it.
//
// White phone surface, ink text, the dark green brand bar and buttons, green for "in order", red only for what is wrong, failed
// or required, amber for "check this". The values are the mock-up's own :root tokens.
import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';

@immutable
class ImiColors extends ThemeExtension<ImiColors> {
  /// Page and card surfaces, the quiet fill of chips and fields, and the hairline border.
  final Color bg, surface, chip, line;

  /// Text: main, secondary, and muted (hints, help, "not started").
  final Color ink, inkSoft, muted;

  /// Brand green. [brand] is for text, icons and borders on a surface; [brandFill] is the filled-button and top-bar colour with
  /// [brandInk] on it ([brandPressed] while pressed); [brandSoft] is the pale tint behind a selected choice.
  final Color brand, brandFill, brandPressed, brandInk, brandSoft;

  /// "In order" and its tint.
  final Color yes, yesSoft;

  /// Wrong / failed / required. [no] is red text on a surface, [noLine] for borders and dots, [noFill] the filled red behind
  /// white text, [noSoft] the pale tint.
  final Color no, noLine, noFill, noSoft;

  /// Check this (amber): text, tint, border, and the fill behind white text.
  final Color warn, warnSoft, warnLine, warnFill;

  const ImiColors({
    required this.bg,
    required this.surface,
    required this.chip,
    required this.line,
    required this.ink,
    required this.inkSoft,
    required this.muted,
    required this.brand,
    required this.brandFill,
    required this.brandPressed,
    required this.brandInk,
    required this.brandSoft,
    required this.yes,
    required this.yesSoft,
    required this.no,
    required this.noLine,
    required this.noFill,
    required this.noSoft,
    required this.warn,
    required this.warnSoft,
    required this.warnLine,
    required this.warnFill,
  });

  /// Louis's brand green (light theme), used as the seed.
  static const green = Color(0xFF0F5C4A);

  static const light = ImiColors(
    bg: Color(0xFFFFFFFF),
    surface: Color(0xFFFFFFFF),
    chip: Color(0xFFF2F5F7),
    line: Color(0xFFD7DEE5),
    ink: Color(0xFF18212B),
    inkSoft: Color(0xFF33404D),
    muted: Color(0xFF5C6B7A),
    brand: green,
    brandFill: green,
    brandPressed: Color(0xFF0A4537),
    brandInk: Color(0xFFFFFFFF),
    brandSoft: Color(0xFFE3F1EC),
    yes: Color(0xFF1F7A3F),
    yesSoft: Color(0xFFE7F5EC),
    no: Color(0xFFB42318),
    noLine: Color(0xFFB42318),
    noFill: Color(0xFFB42318),
    noSoft: Color(0xFFFDECEA),
    warn: Color(0xFFB54708),
    warnSoft: Color(0xFFFFF4E5),
    warnLine: Color(0xFFB54708),
    warnFill: Color(0xFFB54708),
  );

  static const dark = ImiColors(
    bg: Color(0xFF161D24),
    surface: Color(0xFF161D24),
    chip: Color(0xFF1F2830),
    line: Color(0xFF2A3540),
    ink: Color(0xFFE7EDF2),
    inkSoft: Color(0xFFC9D3DC),
    muted: Color(0xFF9AA8B5),
    brand: Color(0xFF36A988), // text and borders: the mock-up's #2f9e7f a shade lighter, 4.7:1 on brandSoft (the fills keep #2f9e7f)
    brandFill: Color(0xFF2F9E7F),
    brandPressed: Color(0xFF268468),
    brandInk: Color(0xFF06130F),
    brandSoft: Color(0xFF173229),
    yes: Color(0xFF43B36B),
    yesSoft: Color(0xFF13301D),
    no: Color(0xFFF0645A),
    noLine: Color(0xFFF0645A),
    noFill: Color(0xFFA8261D),
    noSoft: Color(0xFF3A1714),
    warn: Color(0xFFF0A050),
    warnSoft: Color(0xFF33260F),
    warnLine: Color(0xFFF0A050),
    warnFill: Color(0xFFB54708),
  );

/// A palette is one of two fixed sets: switching theme swaps the whole set.
  @override
  ImiColors copyWith() => this;

  @override
  ImiColors lerp(ThemeExtension<ImiColors>? other, double t) => t < 0.5 || other is! ImiColors ? this : other;
}

/// Sizes, as Louis's mock-up: 48 dp touch targets, 50 dp big buttons, 44 dp secondary buttons and choices, 12 dp rounded cards.
class ImiSize {
  static const double touch = 48;
  static const double mid = 44;
  static const double yesNo = 48;
  static const double button = 50;
  static const double radius = 12;
  static const double radiusBig = 14; // the big buttons
  static const double radiusPart = 16; // the three part cards
  static const double maxContent = 760;
  static const double maxWide = 1100;
  static const double twoPane = 1000; // width from which screens show two panes (tablet landscape)

  /// Window width from which the sidebar is permanent (below it: a hamburger drawer). Material's "expanded" class.
  static const double sidebarBreak = 840;

  /// Window width below which the permanent sidebar starts as the slim rail (the content would be cramped next to 288 px),
  /// unless the person expanded it.
  static const double sidebarRoomy = 1100;
  static const double sidebarFull = 288;
  static const double sidebarRail = 76;

  /// Pane width below which primary buttons and stretching outline buttons take the full width (a phone); from it they keep
  /// their natural width (a primary button between [bigButtonMin] and [bigButtonMax]).
  static const double compact = 600;
  static const double bigButtonMin = 200;
  static const double bigButtonMax = 360;

  /// Yes / No pair: never wider than this; side by side with its question from [questionRow] (pair [yesNoBeside] wide).
  static const double yesNoMax = 400;
  static const double yesNoBeside = 252;
  static const double questionRow = 520;

  /// The MAY / may NOT pair.
  static const double decisionMax = 640;

  /// Number boxes (a temperature, a reading, its number) and the PIN pad.
  static const double numberBox = 170;
  static const double pinPadMax = 340;

  /// Window height below which the screen is "short" (a phone on its side): a 48 high app bar, compact headers.
  static const double shortHeight = 500;
}

/// The smallest text the app uses.
const double minText = 15;

extension ImiThemeX on BuildContext {
  ImiColors get c => Theme.of(this).extension<ImiColors>() ?? ImiColors.light;
  /// Tablet layout: a permanent sidebar and centred dialogs. Splits inside a screen follow the room they get (LayoutBuilder).
  /// A phone on its side (wide but short) is not a tablet: it gets the drawer and the bottom sheet.
  bool get wide {
    final s = MediaQuery.sizeOf(this);
    return s.width >= ImiSize.sidebarBreak && s.height >= ImiSize.shortHeight;
  }

  /// A short window (a phone on its side): compact app bar and headers.
  bool get short => MediaQuery.sizeOf(this).height < ImiSize.shortHeight;

  /// The text scale (1.0 = the default size; larger with the accessibility setting), for width thresholds that hold text.
  double get textScale => MediaQuery.textScalerOf(this).scale(16) / 16;
}

/// The phone's own system font, as the mock-up (Roboto on Android).
const fontFamily = 'Roboto';

ThemeData imiTheme(Brightness b) {
  final c = b == Brightness.dark ? ImiColors.dark : ImiColors.light;
  final dark = b == Brightness.dark;
  // The seed hands Material 3 tinted "container" and surface roles; every one the app can reach is stated here so no wash shows.
  final scheme = ColorScheme.fromSeed(seedColor: ImiColors.green, brightness: b).copyWith(
    primary: c.brandFill,
    onPrimary: c.brandInk,
    primaryContainer: c.brandSoft,
    onPrimaryContainer: c.ink,
    secondary: c.brandFill,
    onSecondary: c.brandInk,
    secondaryContainer: c.brandSoft,
    onSecondaryContainer: c.ink,
    tertiary: c.brandFill,
    onTertiary: c.brandInk,
    tertiaryContainer: c.brandSoft,
    onTertiaryContainer: c.ink,
    surface: c.surface,
    onSurface: c.ink,
    onSurfaceVariant: c.muted,
    surfaceTint: Colors.transparent,
    surfaceContainerLowest: c.surface,
    surfaceContainerLow: c.surface,
    surfaceContainer: c.surface,
    surfaceContainerHigh: c.surface,
    surfaceContainerHighest: c.chip,
    error: c.no,
    onError: Colors.white,
    outline: c.line,
    outlineVariant: c.line,
    inverseSurface: dark ? const Color(0xFFE7EDF2) : const Color(0xFF18212B),
    onInverseSurface: dark ? const Color(0xFF18212B) : const Color(0xFFE7EDF2),
    inversePrimary: dark ? ImiColors.green : const Color(0xFF2F9E7F),
  );
  final border = OutlineInputBorder(
    borderRadius: BorderRadius.circular(ImiSize.radius),
    borderSide: BorderSide(color: c.line, width: 2),
  );
  final base = ThemeData(useMaterial3: true, brightness: b, colorScheme: scheme, fontFamily: fontFamily);
  final text = base.textTheme.apply(fontFamily: fontFamily, bodyColor: c.ink, displayColor: c.ink).copyWith(
        bodyMedium: TextStyle(fontFamily: fontFamily, fontSize: 16, color: c.ink, height: 1.4),
        bodyLarge: TextStyle(fontFamily: fontFamily, fontSize: 17, color: c.ink, height: 1.4),
        bodySmall: TextStyle(fontFamily: fontFamily, fontSize: minText, color: c.muted, height: 1.4),
        labelLarge: const TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w600),
        labelMedium: const TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w600),
        labelSmall: const TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w600),
        titleLarge: TextStyle(fontFamily: fontFamily, fontSize: 22, fontWeight: FontWeight.w700, color: c.ink),
        titleMedium: TextStyle(fontFamily: fontFamily, fontSize: 17, fontWeight: FontWeight.w700, color: c.ink),
      );
  return base.copyWith(
    scaffoldBackgroundColor: c.bg,
    canvasColor: c.surface,
    extensions: [c],
    textTheme: text,
    // The mock-up's header: the dark green bar with white text (dark theme: the lighter green with dark text).
    appBarTheme: AppBarTheme(
      backgroundColor: c.brandFill,
      surfaceTintColor: Colors.transparent,
      foregroundColor: c.brandInk,
      iconTheme: IconThemeData(color: c.brandInk),
      actionsIconTheme: IconThemeData(color: c.brandInk),
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 18, fontWeight: FontWeight.w700, color: c.brandInk),
      systemOverlayStyle: (dark ? SystemUiOverlayStyle.dark : SystemUiOverlayStyle.light).copyWith(statusBarColor: c.brandFill),
    ),
    cardTheme: CardThemeData(color: c.surface, surfaceTintColor: Colors.transparent, elevation: 0),
    dialogTheme: DialogThemeData(
      backgroundColor: c.surface,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      titleTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 20, fontWeight: FontWeight.w700, color: c.ink),
      contentTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 16, color: c.ink, height: 1.4),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: c.surface,
      surfaceTintColor: Colors.transparent,
      modalBackgroundColor: c.surface,
      dragHandleColor: c.line,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
    ),
    datePickerTheme: DatePickerThemeData(
      backgroundColor: c.surface,
      surfaceTintColor: Colors.transparent,
      headerBackgroundColor: c.surface,
      headerForegroundColor: c.ink,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    popupMenuTheme: PopupMenuThemeData(color: c.surface, surfaceTintColor: Colors.transparent),
    menuTheme: MenuThemeData(
      style: MenuStyle(
        backgroundColor: WidgetStatePropertyAll(c.surface),
        surfaceTintColor: const WidgetStatePropertyAll(Colors.transparent),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: scheme.inverseSurface,
      contentTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 16, color: scheme.onInverseSurface),
      behavior: SnackBarBehavior.floating,
    ),
    chipTheme: ChipThemeData(
      backgroundColor: c.chip,
      selectedColor: c.brandSoft,
      disabledColor: c.chip,
      surfaceTintColor: Colors.transparent,
      side: BorderSide(color: c.line, width: 2),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
      labelStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w700, color: c.ink),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: c.surface,
      border: border,
      enabledBorder: border,
      disabledBorder: border,
      focusedBorder: border.copyWith(borderSide: BorderSide(color: c.brand, width: 2)),
      errorBorder: border.copyWith(borderSide: BorderSide(color: c.noLine, width: 2)),
      focusedErrorBorder: border.copyWith(borderSide: BorderSide(color: c.noLine, width: 2)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
      labelStyle: TextStyle(fontFamily: fontFamily, color: c.muted, fontSize: 16),
      floatingLabelStyle: TextStyle(fontFamily: fontFamily, color: c.brand, fontSize: 16, fontWeight: FontWeight.w600),
      hintStyle: TextStyle(fontFamily: fontFamily, color: c.muted, fontSize: 16),
      errorStyle: TextStyle(fontFamily: fontFamily, color: c.no, fontSize: minText, fontWeight: FontWeight.w600),
      prefixIconColor: c.muted,
      suffixIconColor: c.muted,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: ButtonStyle(
        backgroundColor: WidgetStateProperty.resolveWith((s) {
          if (s.contains(WidgetState.disabled)) return c.brandFill.withValues(alpha: 0.35);
          if (s.contains(WidgetState.pressed)) return c.brandPressed;
          return c.brandFill;
        }),
        foregroundColor: WidgetStatePropertyAll(c.brandInk),
        minimumSize: const WidgetStatePropertyAll(Size(64, ImiSize.touch)),
        elevation: const WidgetStatePropertyAll(0),
        shape: WidgetStatePropertyAll(RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radiusBig))),
        textStyle: const WidgetStatePropertyAll(TextStyle(fontFamily: fontFamily, fontSize: 17, fontWeight: FontWeight.w700)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: ButtonStyle(
        foregroundColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.disabled) ? c.muted : c.brand),
        minimumSize: const WidgetStatePropertyAll(Size(48, ImiSize.touch)),
        textStyle: const WidgetStatePropertyAll(TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w700)),
      ),
    ),
    progressIndicatorTheme: ProgressIndicatorThemeData(color: c.brand),
    dividerTheme: DividerThemeData(color: c.line, thickness: 1, space: 1),
    dividerColor: c.line,
    listTileTheme: ListTileThemeData(
      iconColor: c.muted,
      textColor: c.ink,
      titleTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w600, color: c.ink),
      subtitleTextStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, color: c.muted),
    ),
    tooltipTheme: TooltipThemeData(
      textStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, color: scheme.onInverseSurface),
      decoration: BoxDecoration(color: scheme.inverseSurface, borderRadius: BorderRadius.circular(8)),
    ),
    materialTapTargetSize: MaterialTapTargetSize.padded,
  );
}
