// Sign in: once, with signal. Plain error messages. After every sign-in the person chooses a new PIN.
import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../app_services.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import 'pin_screen.dart';

class SignInScreen extends StatefulWidget {
  final String? message;
  const SignInScreen({super.key, this.message});
  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _login = TextEditingController();
  final _pw = TextEditingController();
  bool _busy = false;
  bool _show = false;

  @override
  void initState() {
    super.initState();
    // A reason to sign in again (e.g. the session ended) is shown as the same popup, once the screen is up.
    final m = widget.message;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      // A message of the screen before (e.g. "Saved on this device") must not stay on the sign-in screen.
      ScaffoldMessenger.maybeOf(context)?.clearSnackBars();
      if (m != null && m.isNotEmpty) _alert(m);
    });
  }

  /// A popup titled "Login" with the message and one OK button, at a normal popup width on a tablet.
  Future<void> _alert(String message) {
    final c = context.c;
    return showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        key: const Key('sign-in-alert'),
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        title: Text('Login', style: TextStyle(fontWeight: FontWeight.w900, color: c.ink)),
        content: SizedBox(width: 400, child: Text(message, style: TextStyle(color: c.inkSoft, height: 1.4))),
        actions: [TextButton(key: const Key('sign-in-alert-ok'), onPressed: () => Navigator.of(ctx).pop(), child: const Text('OK'))],
      ),
    );
  }

  /// The sign-in refusals in Veritas's words where Veritas has one; the others in the same plain style.
  String _loginMessage(Object e) {
    if (e is! ImiException) return 'Error!. Try again';
    return switch (e.code) {
      'auth' => 'Login Particulars Entered is Not Correct',
      'not_permitted' => 'User or your Organisation account is no longer valid',
      'network' => 'No signal. Signing in needs signal the first time.',
      'too_many_tries' => 'Too many wrong tries. Wait 15 minutes, then try again.',
      'client_too_old' => 'This app is out of date. Update it, then sign in again.',
      'untrusted_server' => e.message,
      _ => 'There is an error with this login.\nPlease contact your company representative.',
    };
  }

  @override
  void dispose() {
    _login.dispose();
    _pw.dispose();
    super.dispose();
  }

  Future<void> _go() async {
    if (_busy) return;
    if (_login.text.trim().isEmpty || _pw.text.isEmpty) {
      await _alert('Type your login name and your password.');
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() => _busy = true); // the button itself says "Signing in…"; nothing else is shown
    final s = AppServices.of(context);
    final imi = s.imi;
    try {
      final session = await imi.signIn(_login.text.trim(), _pw.text);
      await s.pin.clear(pinOwner(session)); // a new PIN after every sign-in, as the web phone
      _pw.clear();
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => const PinScreen(set: true)));
    } catch (e) {
      // Clear the busy state BEFORE the popup (as Veritas), so the button is not left spinning underneath it.
      if (!mounted) return;
      setState(() => _busy = false);
      _pw.clear();
      await _alert(_loginMessage(e));
      return;
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final short = MediaQuery.sizeOf(context).height < ImiSize.shortHeight;
    final fields = <Widget>[
      TextField(
        key: const Key('login'),
        controller: _login,
        enabled: !_busy,
        autofillHints: const [AutofillHints.username],
        style: TextStyle(fontSize: 16, color: c.ink),
        textInputAction: TextInputAction.next,
        decoration: const InputDecoration(labelText: 'Login name'),
      ),
      SizedBox(height: short ? 10 : 12),
      TextField(
        key: const Key('password'),
        controller: _pw,
        enabled: !_busy,
        obscureText: !_show,
        autofillHints: const [AutofillHints.password],
        style: TextStyle(fontSize: 16, color: c.ink),
        onSubmitted: (_) => _go(),
        decoration: InputDecoration(
          labelText: 'Password',
          suffixIcon: IconButton(
            tooltip: _show ? 'Hide the password' : 'Show the password',
            icon: Icon(_show ? Icons.visibility_off : Icons.visibility),
            onPressed: () => setState(() => _show = !_show),
          ),
        ),
      ),
      SizedBox(height: short ? 14 : 18),
      BigButton(_busy ? 'Signing in…' : 'Sign in', key: const Key('sign-in-go'), expand: true, onPressed: _busy ? null : _go),
      const SizedBox(height: 12),
      Text('Forgot your password? Your manager gives you a one-time code.',
          textAlign: TextAlign.center, style: TextStyle(fontSize: minText, height: 1.4, color: c.muted)),
    ];
    // The sign-in page (29 Nov 2026, Ethan): a full-screen photograph under Louis's dark green, the app's name in white on it, and
    // one white card in the middle with the heading, the two boxes and the big green button. No version number. On a short screen
    // (a small phone, a phone on its side) the name and the card are more compact so "Sign in" stays on the first screen; with the
    // keyboard open the page scrolls and the card stays whole.
    final dark = Theme.of(context).brightness == Brightness.dark;
    final size = MediaQuery.sizeOf(context);
    final compact = size.height < 720;
    final width = size.width;
    final dpr = MediaQuery.devicePixelRatioOf(context);
    const white = Color(0xFFFFFFFF);
    final brand = Column(mainAxisSize: MainAxisSize.min, children: [
      if (!compact) ...[
        Container(
          width: 64,
          height: 64,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: white,
            borderRadius: BorderRadius.circular(18),
            boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 16, offset: Offset(0, 6))],
          ),
          child: Text('IMI', style: TextStyle(color: c.brandFill, fontSize: 22, fontWeight: FontWeight.w900, letterSpacing: 0.5)),
        ),
        const SizedBox(height: 14),
      ],
      Text('IMI Inspector',
          key: const Key('sign-in-app'),
          textAlign: TextAlign.center,
          style: TextStyle(color: white, fontSize: compact ? 24 : 30, fontWeight: FontWeight.w800, letterSpacing: 0.2)),
      const SizedBox(height: 4),
      Text('Food Safety Agency · Independent Meat Inspection',
          textAlign: TextAlign.center,
          style: TextStyle(color: white.withValues(alpha: 0.85), fontSize: minText, height: 1.3)),
    ]);
    final card = Container(
      padding: EdgeInsets.fromLTRB(22, compact ? 18 : 26, 22, compact ? 16 : 22),
      decoration: BoxDecoration(
        color: c.surface,
        borderRadius: BorderRadius.circular(20),
        boxShadow: const [BoxShadow(color: Color(0x59000000), blurRadius: 32, offset: Offset(0, 12))],
      ),
      child: AutofillGroup(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
          Text('Sign in',
              key: const Key('sign-in-title'),
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: c.ink)),
          const SizedBox(height: 4),
          Text('Once, with signal. After that you unlock with your PIN.',
              textAlign: TextAlign.center, style: TextStyle(fontSize: minText, height: 1.35, color: c.muted)),
          SizedBox(height: compact ? 14 : 20),
          ...fields,
        ]),
      ),
    );
    final vPad = compact ? 12.0 : 28.0;
    return Scaffold(
      backgroundColor: c.brandFill,
      body: AnnotatedRegion<SystemUiOverlayStyle>(
        value: SystemUiOverlayStyle.light.copyWith(statusBarColor: const Color(0x00000000)),
        child: Stack(fit: StackFit.expand, children: [
          // The photograph, under a dark green veil in Louis's brand colour (the card and the white words stay easy to read).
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
            child: LayoutBuilder(
              builder: (context, box) => SingleChildScrollView(
                padding: EdgeInsets.symmetric(horizontal: 20, vertical: vPad),
                child: ConstrainedBox(
                  // At least the screen's height, so the name and the card sit in the middle; taller content simply scrolls.
                  constraints: BoxConstraints(minHeight: (box.maxHeight - 2 * vPad).clamp(0.0, double.infinity)),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 420),
                      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        brand,
                        SizedBox(height: compact ? 16 : 26),
                        card,
                      ]),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ]),
      ),
    );
  }
}
