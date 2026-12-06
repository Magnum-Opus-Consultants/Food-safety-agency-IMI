// Design tokens: the Food Safety Agency (Veritas) palette, light and dark, and the Material 3 theme built from it.
//
// Few colours: white (dark: charcoal) surfaces, ink text, the logo teal for the brand and for "in order", the logo red only for
// what is wrong, failed or required, and the notice amber for "check this". Every text/background pair used by the screens is
// at least WCAG AA (4.5:1); where a logo colour itself falls short as text, a deeper (light) or lighter (dark) shade of it is used
// for text and the logo colour stays for borders, dots and fills behind large text.
import 'package:material_ui/material_ui.dart';

@immutable
class ImiColors extends ThemeExtension<ImiColors> {
  /// Page and card surfaces, the quiet fill of chips and fields, and the hairline border.
  final Color bg, surface, chip, line;

  /// Text: main, secondary, and muted (hints, help, "not started").
  final Color ink, inkSoft, muted;

  /// Teal. [brand] is for text, icons and borders on a surface; [brandFill] is the filled-button colour with [brandInk] on it;
  /// [brandSoft] is the pale tint behind a selected choice.
  final Color brand, brandFill, brandInk, brandSoft;

  /// "In order" (teal family, as Veritas marks compliant) and its tint.
  final Color yes, yesSoft;

  /// Wrong / failed / required. [no] is red text on a surface, [noLine] the logo red for borders and dots, [noFill] the filled
  /// red behind white text, [noSoft] the pale tint.
  final Color no, noLine, noFill, noSoft;

  /// Check this (the notice amber): text, tint, border, and the fill behind white text.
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

  /// Logo colours, identical in both themes.
  static const teal = Color(0xFF007890);
  static const tealPressed = Color(0xFF005E71);
  static const logoRed = Color(0xFFEC343C);
  static const logoGrey = Color(0xFF6D6D6D);

  static const light = ImiColors(
    bg: Color(0xFFFFFFFF),
    surface: Color(0xFFFFFFFF),
    chip: Color(0xFFF6F6F6),
    line: Color(0xFFDCDCDC),
    ink: Color(0xFF1D1D1D),
    inkSoft: Color(0xFF3C3C3C),
    muted: Color(0xFF6D6D6D),
    brand: teal, // 5.14:1 on white, 4.75:1 on chip, 4.6:1 on brandSoft
    brandFill: teal,
    brandInk: Color(0xFFFFFFFF), // 5.14:1 on teal
    brandSoft: Color(0xFFE9F4F6),
    yes: teal,
    yesSoft: Color(0xFFE9F4F6),
    no: Color(0xFFC42630), // logo red is 4.1:1 on white: a deeper red for text (5.73:1; 5.0:1 on noSoft)
    noLine: logoRed,
    noFill: Color(0xFFC42630), // white on it 5.73:1 (white on the logo red is 4.1:1)
    noSoft: Color(0xFFFDECEC),
    warn: Color(0xFF8A5A00), // 5.44:1 on warnSoft
    warnSoft: Color(0xFFFFF4E0),
    warnLine: Color(0xFFE8C88A),
    warnFill: Color(0xFF8A5A00),
  );

  /// Charcoal, not pure black.
  static const dark = ImiColors(
    bg: Color(0xFF171717),
    surface: Color(0xFF171717),
    chip: Color(0xFF242424),
    line: Color(0xFF3A3A3A),
    ink: Color(0xFFF2F2F2),
    inkSoft: Color(0xFFD8D8D8),
    muted: Color(0xFF9C9C9C), // 6.5:1 on surface, 5.65:1 on chip
    brand: Color(0xFF5CBDD0), // the logo teal is 3.5:1 on charcoal: a lighter teal for text (8.2:1)
    brandFill: teal,
    brandInk: Color(0xFFFFFFFF),
    brandSoft: Color(0xFF0B2F37),
    yes: Color(0xFF5CBDD0),
    yesSoft: Color(0xFF0B2F37),
    no: Color(0xFFFF6B70), // 6.5:1 on surface, 5.8:1 on noSoft
    noLine: logoRed,
    noFill: Color(0xFFC42630),
    noSoft: Color(0xFF3A1714),
    warn: Color(0xFFE8C27A),
    warnSoft: Color(0xFF3A2E12),
    warnLine: Color(0xFF5C4A20),
    warnFill: Color(0xFF8A5A00),
  );

  /// A palette is one of two fixed sets: switching theme swaps the whole set.
  @override
  ImiColors copyWith() => this;

  @override
  ImiColors lerp(ThemeExtension<ImiColors>? other, double t) => t < 0.5 || other is! ImiColors ? this : other;
}

/// Sizes, as Veritas: standard 48 dp touch targets and buttons, 44 dp secondary buttons and choices, compact cards.
class ImiSize {
  static const double touch = 48;
  static const double mid = 44;
  static const double yesNo = 48;
  static const double button = 48;
  static const double radius = 10;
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

const fontFamily = 'Poppins';

ThemeData imiTheme(Brightness b) {
  final c = b == Brightness.dark ? ImiColors.dark : ImiColors.light;
  final dark = b == Brightness.dark;
  // The seed hands Material 3 tinted "container" and surface roles; every one the app can reach is stated here so no wash shows.
  final scheme = ColorScheme.fromSeed(seedColor: ImiColors.teal, brightness: b).copyWith(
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
    inverseSurface: dark ? const Color(0xFFF2F2F2) : const Color(0xFF1D1D1D),
    onInverseSurface: dark ? const Color(0xFF1D1D1D) : const Color(0xFFF2F2F2),
    inversePrimary: dark ? ImiColors.teal : const Color(0xFF5CBDD0),
  );
  final border = OutlineInputBorder(
    borderRadius: BorderRadius.circular(10),
    borderSide: BorderSide(color: c.line),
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
    // Flat app bar on the plain surface with ink text; the thin bottom line is drawn by ImiAppBar.
    appBarTheme: AppBarTheme(
      backgroundColor: c.surface,
      surfaceTintColor: Colors.transparent,
      foregroundColor: c.ink,
      iconTheme: IconThemeData(color: c.ink),
      actionsIconTheme: IconThemeData(color: c.ink),
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(fontFamily: fontFamily, fontSize: 19, fontWeight: FontWeight.w700, color: c.ink),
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
      side: BorderSide(color: c.line),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      labelStyle: TextStyle(fontFamily: fontFamily, fontSize: minText, fontWeight: FontWeight.w600, color: c.ink),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: c.chip,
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
          if (s.contains(WidgetState.pressed)) return ImiColors.tealPressed;
          return c.brandFill;
        }),
        foregroundColor: WidgetStatePropertyAll(c.brandInk),
        minimumSize: const WidgetStatePropertyAll(Size(64, ImiSize.touch)),
        elevation: const WidgetStatePropertyAll(0),
        shape: WidgetStatePropertyAll(RoundedRectangleBorder(borderRadius: BorderRadius.circular(10))),
        textStyle: const WidgetStatePropertyAll(TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w700)),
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
