// Sign in: once, with signal. Plain error messages. After every sign-in the person chooses a new PIN.
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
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

  /// As Veritas's sign-in: a popup titled "Login" with the message and one OK button, at a normal popup width on a tablet.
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
    final dark = Theme.of(context).brightness == Brightness.dark;
    final size = MediaQuery.sizeOf(context);
    // A short window (a phone on its side): a smaller logo and no dividers; with the width for it, the logo on the left and the
    // form on the right, so "Sign in" is on the first screen.
    final short = size.height < ImiSize.shortHeight;
    final twoCols = short && size.width >= 600;
    final mark = Row(mainAxisAlignment: MainAxisAlignment.center, children: [
      ClipRRect(
        borderRadius: BorderRadius.circular(8),
        child: Image.asset('assets/images/imi_logo.png', key: const Key('imi-logo'), width: 34, height: 34,
            errorBuilder: (_, _, _) => const SizedBox.shrink()),
      ),
      const SizedBox(width: 10),
      Flexible(
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text('IMI Inspector', style: TextStyle(color: c.brand, fontSize: 18, fontWeight: FontWeight.w700)),
        ),
      ),
    ]);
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
      SizedBox(height: short ? 14 : 20),
      BigButton(_busy ? 'Signing in…' : 'Sign in', key: const Key('sign-in-go'), expand: true, onPressed: _busy ? null : _go),
      if (!short) ...[const SizedBox(height: 14), Divider(color: c.line, height: 1)],
      const SizedBox(height: 10),
      const Small('Forgot your password? Your manager gives you a one-time code.'),
    ];
    // As Veritas: the form on an opaque card over a charcoal page, the logo inside the card, the version underneath.
    final card = Container(
      padding: short ? const EdgeInsets.fromLTRB(20, 16, 20, 14) : const EdgeInsets.fromLTRB(22, 26, 22, 24),
      decoration: BoxDecoration(
        color: c.surface,
        borderRadius: BorderRadius.circular(18),
        border: dark ? Border.all(color: c.line) : null,
        boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 24, offset: Offset(0, 8))],
      ),
      child: AutofillGroup(
        child: twoCols
            ? Row(crossAxisAlignment: CrossAxisAlignment.center, children: [
                Expanded(
                  flex: 4,
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const FsaLogo(width: 150),
                    const SizedBox(height: 12),
                    mark,
                  ]),
                ),
                const SizedBox(width: 20),
                Expanded(flex: 6, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: fields)),
              ])
            : Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Center(child: FsaLogo(width: short ? 96 : 168)),
                SizedBox(height: short ? 8 : 14),
                // The app's own mark under the FSA logo: the IMI icon and the app name.
                mark,
                if (!short) ...[
                  const SizedBox(height: 20),
                  Divider(color: c.line, height: 1),
                  const SizedBox(height: 22),
                ] else
                  const SizedBox(height: 14),
                ...fields,
              ]),
      ),
    );
    final width = MediaQuery.sizeOf(context).width;
    final dpr = MediaQuery.devicePixelRatioOf(context);
    return Scaffold(
      backgroundColor: dark ? const Color(0xFF0E0E0E) : const Color(0xFF1D1D1D),
      body: Stack(fit: StackFit.expand, children: [
        // As Veritas's sign-in: the photograph behind, under a dark scrim so the card and the version stay readable.
        RepaintBoundary(
          child: Stack(fit: StackFit.expand, children: [
            Image.asset(
              'assets/images/bg_meat.webp',
              key: const Key('signin-background'),
              fit: BoxFit.cover,
              filterQuality: FilterQuality.medium,
              cacheWidth: (width * dpr).round().clamp(480, 1456),
              errorBuilder: (_, _, _) => const SizedBox.shrink(),
            ),
            const DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0xB3000000), Color(0x73000000), Color(0xC7000000)],
                  stops: [0.0, 0.45, 1.0],
                ),
              ),
            ),
          ]),
        ),
        SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: short ? const EdgeInsets.fromLTRB(16, 12, 16, 12) : const EdgeInsets.fromLTRB(16, 32, 16, 24),
            child: ConstrainedBox(
              constraints: BoxConstraints(maxWidth: twoCols ? 720 : 480),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                card,
                SizedBox(height: short ? 8 : 20),
                Text('Version ${ImiConfig.appVersion}',
                    key: const Key('app-version'),
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: minText, color: Color(0xD9FFFFFF))),
              ]),
            ),
          ),
        ),
        ),
      ]),
    );
  }
}
