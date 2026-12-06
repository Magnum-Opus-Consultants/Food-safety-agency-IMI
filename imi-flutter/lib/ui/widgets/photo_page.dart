// The look of the sign-in and PIN pages (29 Nov 2026, Ethan): a full-screen photograph under Louis's dark green, white words on it,
// and one white card. Shared so the two pages always match.
import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';

import '../theme/tokens.dart';

/// The page: the photograph, the green veil, the light status bar; [child] in the safe area; [topRight] (e.g. Sign out) on the photo.
class ImiPhotoPage extends StatelessWidget {
  final Widget child;
  final Widget? topRight;
  const ImiPhotoPage({super.key, required this.child, this.topRight});

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final width = MediaQuery.sizeOf(context).width;
    final dpr = MediaQuery.devicePixelRatioOf(context);
    return Scaffold(
      backgroundColor: c.brandFill,
      body: AnnotatedRegion<SystemUiOverlayStyle>(
        value: SystemUiOverlayStyle.light.copyWith(statusBarColor: const Color(0x00000000)),
        child: Stack(fit: StackFit.expand, children: [
          RepaintBoundary(
            child: Stack(fit: StackFit.expand, children: [
              Image.asset(
                'assets/images/bg_meat.webp',
                key: const Key('signin-background'),
                fit: BoxFit.cover,
                alignment: const Alignment(-0.45, 0), // an upright phone shows the steaks, not the blurred edge
                filterQuality: FilterQuality.medium,
                cacheWidth: (width * dpr).round().clamp(480, 1456),
                errorBuilder: (_, _, _) => const SizedBox.shrink(),
              ),
              DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: dark
                        ? const [Color(0xF0061A15), Color(0xD90A2E25), Color(0xF5040F0C)]
                        : const [Color(0xC20A4A3B), Color(0x8C0F5C4A), Color(0xE6062E25)],
                    stops: const [0.0, 0.5, 1.0],
                  ),
                ),
              ),
            ]),
          ),
          SafeArea(
            child: Stack(fit: StackFit.expand, children: [
              child,
              if (topRight != null) Positioned(top: 4, right: 8, child: topRight!),
            ]),
          ),
        ]),
      ),
    );
  }
}

/// The white card of the photo pages.
class ImiPhotoCard extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  const ImiPhotoCard({super.key, required this.child, this.padding = const EdgeInsets.fromLTRB(22, 24, 22, 22)});
  @override
  Widget build(BuildContext context) => Container(
        padding: padding,
        decoration: BoxDecoration(
          color: context.c.surface,
          borderRadius: BorderRadius.circular(20),
          boxShadow: const [BoxShadow(color: Color(0x59000000), blurRadius: 32, offset: Offset(0, 12))],
        ),
        child: child,
      );
}

/// The white "IMI" badge.
class ImiBadge extends StatelessWidget {
  final double size;
  const ImiBadge({super.key, this.size = 64});
  @override
  Widget build(BuildContext context) => Container(
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: const Color(0xFFFFFFFF),
          borderRadius: BorderRadius.circular(size * 0.28),
          boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 16, offset: Offset(0, 6))],
        ),
        child: Text('IMI', style: TextStyle(color: context.c.brandFill, fontSize: size * 0.34, fontWeight: FontWeight.w900, letterSpacing: 0.5)),
      );
}
