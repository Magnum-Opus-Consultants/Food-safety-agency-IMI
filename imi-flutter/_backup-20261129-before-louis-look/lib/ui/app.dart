// The app: theme (light and dark), the services holder, and the boot screen.
import 'package:material_ui/material_ui.dart';

import '../security/auto_lock.dart';
import 'app_services.dart';
import 'screens/boot_screen.dart';
import 'theme/tokens.dart';

class ImiApp extends StatelessWidget {
  final ServiceBundle services;
  final Widget? home;
  const ImiApp({super.key, required this.services, this.home});

  @override
  Widget build(BuildContext context) {
    return AppServices(
      imi: services.imi,
      pin: services.pin,
      rules: services.rules,
      fake: services.fake,
      updates: services.updates,
      child: MaterialApp(
        title: 'IMI Inspector',
        debugShowCheckedModeBanner: false,
        theme: imiTheme(Brightness.light),
        darkTheme: imiTheme(Brightness.dark),
        themeMode: ThemeMode.system, // follows the device's light / dark setting
        navigatorKey: imiNavigatorKey,
        // Back to the PIN after 5 minutes without a touch, or on return after more than 60 s away. Locks only; clears nothing.
        builder: (context, child) => AutoLock(
          canLock: () => services.imi.session != null,
          onLock: () {
            // A message of the screen left behind (e.g. "Saved on this device") must not stay on the PIN screen.
            final nav = imiNavigatorKey.currentState;
            if (nav == null) return;
            ScaffoldMessenger.maybeOf(nav.context)?.clearSnackBars();
            nav.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const BootScreen()), (_) => false);
          },
          child: child!,
        ),
        home: home ?? const BootScreen(),
      ),
    );
  }
}
