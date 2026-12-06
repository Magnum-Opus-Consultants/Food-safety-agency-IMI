// Splash: start the services, then Sign in / Set PIN / Enter PIN.
import 'package:material_ui/material_ui.dart';

import '../app_services.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import 'pin_screen.dart';
import 'sign_in_screen.dart';

class BootScreen extends StatefulWidget {
  const BootScreen({super.key});
  @override
  State<BootScreen> createState() => _BootScreenState();
}

class _BootScreenState extends State<BootScreen> {
  String? _error;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    WidgetsBinding.instance.addPostFrameCallback((_) => _boot());
  }

  bool _started = false;

  Future<void> _boot() async {
    final s = AppServices.of(context);
    try {
      await s.imi.init();
      final session = s.imi.session;
      Widget next;
      if (session == null) {
        next = const SignInScreen();
      } else {
        final has = await s.pin.hasPin(pinOwner(session));
        if (has) {
          next = const PinScreen(set: false);
        } else {
          // Signed in but no PIN on this device (e.g. the app was closed before a PIN was chosen, or the PIN was cleared).
          // NEVER let whoever holds the device choose a PIN here: that would open the app without the password. Forget the
          // sign-in on this device (unsent work and days are kept) and ask for the password again; a PIN is chosen after it.
          await s.imi.localSignOut();
          next = const SignInScreen(message: 'Please sign in again. After signing in you choose your PIN.');
        }
      }
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        PageRouteBuilder(
          pageBuilder: (_, _, _) => next,
          transitionsBuilder: (_, a, _, child) => FadeTransition(opacity: a, child: child),
        ),
      );
    } catch (e) {
      setState(() => _error = 'The app could not start: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Scaffold(
      backgroundColor: c.surface,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const FsaLogo(width: 168),
                    const SizedBox(height: 20),
                    Text(
                      'IMI Inspector',
                      style: TextStyle(color: c.ink, fontSize: 24, fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Independent Meat Inspection',
                      style: TextStyle(color: c.muted, fontSize: minText),
                    ),
                    const SizedBox(height: 28),
                    if (_error == null)
                      const CircularProgressIndicator()
                    else ...[
                      Notice(NoticeKind.alert, text: _error),
                      const SizedBox(height: 12),
                      BigButton(
                        'Try again',
                        onPressed: () {
                          setState(() => _error = null);
                          _boot();
                        },
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
