// Choose a PIN (4 to 6 digits, twice) / Enter the PIN, on a big number pad. Wrong PIN: "n tries left"; at the end, Sign in again.
import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../app_services.dart';
import '../theme/tokens.dart';
import '../widgets/photo_page.dart';
import '../words.dart';
import 'home_screen.dart';
import 'sign_in_screen.dart';

class PinScreen extends StatefulWidget {
  final bool set;
  const PinScreen({super.key, required this.set});
  @override
  State<PinScreen> createState() => _PinScreenState();
}

class _PinScreenState extends State<PinScreen> {
  String _pin = '';
  String? _first; // set mode: the first entry, waiting for "again"
  String? _msg;
  bool _busy = false;
  int? _left;

  String get _owner => pinOwner(AppServices.of(context).imi.session);

  @override
  void initState() {
    super.initState();
    // A message of the screen before (e.g. "Saved on this device") must not stay on the PIN screen after a lock.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ScaffoldMessenger.maybeOf(context)?.clearSnackBars();
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!widget.set && _left == null) {
      AppServices.of(context).pin
          .failsLeft(_owner)
          .then((n) {
            if (mounted) setState(() => _left = n);
          })
          .catchError((_) {});
    }
  }

  void _tap(String d) {
    if (_busy || _pin.length >= 6) return;
    setState(() {
      _pin += d;
      _msg = null;
    });
  }

  void _del() {
    if (_pin.isEmpty) return;
    setState(() => _pin = _pin.substring(0, _pin.length - 1));
  }

  Future<void> _ok() async {
    if (_busy) return;
    if (!RegExp(r'^\d{4,6}$').hasMatch(_pin)) {
      setState(() => _msg = 'Use 4 to 6 digits.');
      return;
    }
    final s = AppServices.of(context);
    final nav = Navigator.of(context);
    setState(() => _busy = true);
    try {
      if (widget.set) {
        if (_first == null) {
          setState(() {
            _first = _pin;
            _pin = '';
          });
          return;
        }
        if (_first != _pin) {
          setState(() {
            _msg = 'The two PINs differ. Choose the PIN again.';
            _first = null;
            _pin = '';
          });
          return;
        }
        await s.pin.setPin(_owner, _pin);
        // The PIN is chosen right after a sign-in with the password: a fresh sign-in (the update popup asks again).
        nav.pushReplacement(MaterialPageRoute(builder: (_) => const HomeScreen(freshSignIn: true)));
      } else {
        final ok = await s.pin.checkPin(_owner, _pin);
        if (ok) {
          nav.pushReplacement(MaterialPageRoute(builder: (_) => const HomeScreen()));
          return;
        }
        final left = await s.pin.failsLeft(_owner);
        if (left <= 0) {
          await s.imi.localSignOut(); // keeps the outbox and the days, as the web phone does
          nav.pushAndRemoveUntil(
            MaterialPageRoute(
              builder: (_) => const SignInScreen(
                message: 'Too many wrong PINs. Sign in again with your password (needs signal). Work not yet sent is kept.',
              ),
            ),
            (_) => false,
          );
          return;
        }
        setState(() {
          _left = left;
          _pin = '';
          _msg = 'Wrong PIN. $left ${left == 1 ? 'try' : 'tries'} left.';
        });
      }
    } on ImiException catch (e) {
      setState(() {
        _msg = plainError(e);
        _pin = '';
        _first = null;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _signOut() async {
    final nav = Navigator.of(context);
    await AppServices.of(context).imi.signOut();
    nav.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const SignInScreen()), (_) => false);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final name = AppServices.of(context).imi.session?.displayName;
    final title = widget.set ? (_first == null ? 'Choose a PIN' : 'Type the PIN again') : 'Enter your PIN';
    const white = Color(0xFFFFFFFF);
    // The pad: at most 340 wide, round-cornered keys on a quiet grey, the tick in green; the key height comes from the room there is.
    Widget pad(double keyH) {
      Widget key(String label, {VoidCallback? onTap, IconData? icon, Key? k, bool ok = false}) => Expanded(
            child: Padding(
              padding: const EdgeInsets.all(5),
              child: SizedBox(
                height: keyH,
                child: FilledButton(
                  key: k ?? Key('pin-key-$label'),
                  onPressed: _busy ? null : onTap,
                  style: FilledButton.styleFrom(
                    minimumSize: Size.zero,
                    padding: EdgeInsets.zero,
                    elevation: 0,
                    backgroundColor: ok ? c.brandFill : c.chip,
                    foregroundColor: ok ? c.brandInk : c.ink,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                    textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 26, fontWeight: FontWeight.w600),
                  ),
                  child: icon != null ? Icon(icon, size: 26) : FittedBox(fit: BoxFit.scaleDown, child: Text(label)),
                ),
              ),
            ),
          );
      Widget row(List<String> ds) => Row(children: [for (final d in ds) key(d, onTap: () => _tap(d))]);
      return ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: ImiSize.pinPadMax),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          row(['1', '2', '3']),
          row(['4', '5', '6']),
          row(['7', '8', '9']),
          Row(children: [
            key('del', onTap: _del, icon: Icons.backspace_outlined, k: const Key('pin-del')),
            key('0', onTap: () => _tap('0')),
            key('ok', onTap: _ok, icon: Icons.check_rounded, k: const Key('pin-ok'), ok: true),
          ]),
        ]),
      );
    }

    final head = Column(mainAxisSize: MainAxisSize.min, children: [
      if (name != null) Text(name, textAlign: TextAlign.center, style: TextStyle(color: c.muted, fontSize: minText, fontWeight: FontWeight.w600)),
      const SizedBox(height: 4),
      Text(title, key: const Key('pin-title'), textAlign: TextAlign.center, style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: c.ink)),
      const SizedBox(height: 4),
      Text(widget.set ? '4 to 6 digits. It stays on this device.' : 'Your PIN opens the app on this device.',
          textAlign: TextAlign.center, style: TextStyle(fontSize: minText, color: c.muted, height: 1.35)),
      const SizedBox(height: 18),
      Row(mainAxisAlignment: MainAxisAlignment.center, children: [
        for (var i = 0; i < 6; i++)
          AnimatedContainer(
            duration: const Duration(milliseconds: 120),
            margin: const EdgeInsets.symmetric(horizontal: 7),
            width: 16,
            height: 16,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: i < _pin.length ? c.brandFill : c.chip,
              border: Border.all(color: i < _pin.length ? c.brandFill : c.line, width: 2),
            ),
          ),
      ]),
      const SizedBox(height: 10),
      SizedBox(
        height: 44,
        child: Center(
          child: _msg != null
              ? Text(_msg!, key: const Key('pin-msg'), textAlign: TextAlign.center, style: TextStyle(color: c.no, fontWeight: FontWeight.w600, fontSize: 16))
              : (!widget.set && _left != null && _left! < 5
                  ? Text('$_left tries left', style: TextStyle(color: c.warn, fontSize: minText, fontWeight: FontWeight.w600))
                  : null),
        ),
      ),
    ]);

    // Sign out (on the photo, top right, in white) only when unlocking: choosing a PIN right after the sign-in has nothing to leave.
    final signOut = widget.set
        ? null
        : TextButton.icon(
            key: const Key('pin-signout'),
            onPressed: _signOut,
            icon: const Icon(Icons.logout, size: 20),
            label: const Text('Sign out'),
            style: TextButton.styleFrom(foregroundColor: white, textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 16, fontWeight: FontWeight.w700)),
          );

    return ImiPhotoPage(
      topRight: signOut,
      child: LayoutBuilder(builder: (context, box) {
        final ts = context.textScale.clamp(1.0, 1.5);
        // Side by side (the title, dots and message on the left, the pad on the right) whenever the window is wider than tall: on a
        // phone on its side the title and the message then never scroll away while typing.
        final side = box.maxWidth >= 560 && box.maxWidth > box.maxHeight;
        if (side) {
          final keyH = ((box.maxHeight - 48 - 4 * 10) / 4).clamp(40.0, 60.0);
          return Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 820),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                child: ImiPhotoCard(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
                  child: Row(children: [
                    Expanded(child: Center(child: SingleChildScrollView(child: head))),
                    const SizedBox(width: 16),
                    Flexible(child: Center(child: SingleChildScrollView(child: pad(keyH)))),
                  ]),
                ),
              ),
            ),
          );
        }
        // Stacked: the badge and the name on the photo, then the card; the keys take what is left (40 to 64 each).
        final compact = box.maxHeight < 700;
        final brandH = compact ? 44.0 : 112.0;
        final keyH = ((box.maxHeight - brandH - 60 - 190 * ts - 48 - 4 * 10) / 4).clamp(40.0, 64.0);
        return Center(
          child: SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(20, compact ? 40 : 44, 20, 16),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (!compact) ...[const Center(child: ImiBadge(size: 56)), const SizedBox(height: 10)],
                Text('IMI Inspector',
                    textAlign: TextAlign.center, style: TextStyle(color: white, fontSize: compact ? 20 : 24, fontWeight: FontWeight.w800)),
                SizedBox(height: compact ? 10 : 18),
                ImiPhotoCard(
                  padding: EdgeInsets.fromLTRB(18, compact ? 16 : 22, 18, compact ? 14 : 18),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [head, pad(keyH)]),
                ),
              ]),
            ),
          ),
        );
      }),
    );
  }
}
