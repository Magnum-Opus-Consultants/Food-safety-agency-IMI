// Auto-lock: back to the PIN screen after [idleTimeout] (5 minutes) without a touch, or when the app comes back after more than
// [backgroundTimeout] (60 seconds) in the background. Locking only calls [onLock] (the app shows the PIN screen): it never signs out
// and never clears data.
//
// Wiring (lib/ui/app.dart), in MaterialApp:
//   navigatorKey: imiNavigatorKey,
//   builder: (context, child) => AutoLock(canLock: () => services.imi.session != null,
//       onLock: () => imiNavigatorKey.currentState?.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const BootScreen()), (_) => false),
//       child: child!),
// (BootScreen sends a signed-in person to the PIN screen, anyone else to Sign in.)
import 'dart:async';

import 'package:flutter/widgets.dart';

/// A navigator key the app can give its MaterialApp, so [AutoLock.onLock] can show the PIN screen from outside any route.
final GlobalKey<NavigatorState> imiNavigatorKey = GlobalKey<NavigatorState>();

const Duration autoLockIdle = Duration(minutes: 5);
const Duration autoLockBackground = Duration(seconds: 60);

/// The timer logic, without widgets (tested on its own). Call [touch] on every touch, [backgrounded]/[foregrounded] on app lifecycle.
class AutoLockController {
  final Duration idleTimeout;
  final Duration backgroundTimeout;
  final void Function() onLock;
  final bool Function() canLock;
  final DateTime Function() now;

  Timer? _idle;
  DateTime? _wentAway;
  bool _disposed = false;

  AutoLockController({
    required this.onLock,
    bool Function()? canLock,
    this.idleTimeout = autoLockIdle,
    this.backgroundTimeout = autoLockBackground,
    DateTime Function()? now,
  })  : canLock = canLock ?? _always,
        now = now ?? DateTime.now;

  static bool _always() => true;

  /// True while the app is in the background.
  bool get away => _wentAway != null;

  /// Starts (or restarts) the idle timer.
  void start() => _restart();

  /// A touch: the idle time starts again.
  void touch() {
    if (!away) _restart();
  }

  /// The app went to the background (paused/hidden): remember when; the idle timer stops.
  void backgrounded() {
    _wentAway ??= now();
    _idle?.cancel();
  }

  /// The app is back: lock when it was away longer than [backgroundTimeout], else carry on with a fresh idle timer.
  void foregrounded() {
    final at = _wentAway;
    _wentAway = null;
    if (at != null && now().difference(at) > backgroundTimeout) {
      _idle?.cancel();
      _lock();
    } else {
      _restart();
    }
  }

  void _restart() {
    _idle?.cancel();
    if (_disposed) return;
    _idle = Timer(idleTimeout, _lock); // one lock per idle spell: the next touch starts the count again
  }

  void _lock() {
    if (_disposed || !canLock()) return;
    onLock();
  }

  void dispose() {
    _disposed = true;
    _idle?.cancel();
  }
}

/// Wraps the app: counts every touch (without taking it from the widgets below) and watches the app going to the background.
class AutoLock extends StatefulWidget {
  final Widget child;

  /// Show the PIN screen. Must not sign out or clear anything.
  final VoidCallback onLock;

  /// Asked at lock time: false (e.g. nobody signed in) = do nothing.
  final bool Function()? canLock;
  final Duration idleTimeout;
  final Duration backgroundTimeout;

  /// The clock for the background time (tests).
  final DateTime Function()? now;

  const AutoLock({
    super.key,
    required this.child,
    required this.onLock,
    this.canLock,
    this.idleTimeout = autoLockIdle,
    this.backgroundTimeout = autoLockBackground,
    this.now,
  });

  @override
  State<AutoLock> createState() => _AutoLockState();
}

class _AutoLockState extends State<AutoLock> with WidgetsBindingObserver {
  late final AutoLockController _c = AutoLockController(
    onLock: () => widget.onLock(),
    canLock: () => widget.canLock?.call() ?? true,
    idleTimeout: widget.idleTimeout,
    backgroundTimeout: widget.backgroundTimeout,
    now: widget.now,
  );

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _c.start();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    switch (state) {
      case AppLifecycleState.hidden:
      case AppLifecycleState.paused:
      case AppLifecycleState.detached:
        _c.backgrounded();
      case AppLifecycleState.resumed:
        _c.foregrounded();
      case AppLifecycleState.inactive:
        break; // a dialog over the app, the notification shade: not "away"
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Listener(
        behavior: HitTestBehavior.translucent,
        onPointerDown: (_) => _c.touch(),
        onPointerMove: (_) => _c.touch(),
        onPointerSignal: (_) => _c.touch(),
        child: widget.child,
      );
}
