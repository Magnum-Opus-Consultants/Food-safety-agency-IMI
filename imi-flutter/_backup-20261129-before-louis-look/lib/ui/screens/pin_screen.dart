// Choose a PIN (4 to 6 digits, twice) / Enter the PIN, on a big number pad. Wrong PIN: "n tries left"; at the end, Sign in again.
import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../app_services.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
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
        nav.pushReplacement(MaterialPageRoute(builder: (_) => const HomeScreen()));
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
    // The pad: at most 340 wide, keys at most 100 x 64; the key height comes from the room there is (see below).
    Widget pad(double keyH) {
      Widget key(String label, {VoidCallback? onTap, IconData? icon, Key? k, Color? bg, Color? fg}) => Expanded(
            child: Padding(
              padding: const EdgeInsets.all(6),
              child: SizedBox(
                height: keyH,
                child: FilledButton(
                  key: k ?? Key('pin-key-$label'),
                  onPressed: _busy ? null : onTap,
                  style: FilledButton.styleFrom(
                    minimumSize: Size.zero,
                    padding: EdgeInsets.zero,
                    backgroundColor: bg ?? c.chip,
                    foregroundColor: fg ?? c.ink,
                    side: bg == null ? BorderSide(color: c.line) : null,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
                    textStyle: const TextStyle(fontFamily: fontFamily, fontSize: 24, fontWeight: FontWeight.w600),
                  ),
                  child: icon != null ? Icon(icon, size: 26) : FittedBox(fit: BoxFit.scaleDown, child: Text(label)),
                ),
              ),
            ),
          );
      Widget row(List<String> ds) => Row(children: [for (final d in ds) key(d, onTap: () => _tap(d))]);
      return ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: ImiSize.pinPadMax),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            row(['1', '2', '3']),
            row(['4', '5', '6']),
            row(['7', '8', '9']),
            Row(
              children: [
                key('del', onTap: _del, icon: Icons.backspace_outlined, k: const Key('pin-del')),
                key('0', onTap: () => _tap('0')),
                key('ok', onTap: _ok, icon: Icons.check, k: const Key('pin-ok'), bg: c.brandFill, fg: c.brandInk),
              ],
            ),
          ],
        ),
      );
    }

    final head = Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (name != null) Small(name),
        const SizedBox(height: 4),
        Text(title, key: const Key('pin-title'), style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 4),
        Small(widget.set ? '4 to 6 digits. It stays on this device.' : 'Your PIN opens the app on this device.'),
        const SizedBox(height: 18),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            for (var i = 0; i < 6; i++)
              Container(
                margin: const EdgeInsets.symmetric(horizontal: 7),
                width: 16,
                height: 16,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: i < _pin.length ? c.brand : Colors.transparent,
                  border: Border.all(color: i < _pin.length ? c.brand : c.muted, width: 1.5),
                ),
              ),
          ],
        ),
        const SizedBox(height: 12),
        SizedBox(
          height: 48,
          child: _msg != null
              ? Text(
                  _msg!,
                  key: const Key('pin-msg'),
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.no, fontWeight: FontWeight.w600, fontSize: 16),
                )
              : (!widget.set && _left != null && _left! < 5
                    ? Text(
                        '$_left tries left',
                        style: TextStyle(color: c.warn, fontSize: minText, fontWeight: FontWeight.w600),
                      )
                    : null),
        ),
      ],
    );

    return Scaffold(
      appBar: imiAppBar(
        context,
        title: 'IMI Inspector',
        showBack: false,
        actions: [if (!widget.set) TextButton(onPressed: _signOut, child: const Text('Sign out'))],
      ),
      body: SafeArea(
        top: false,
        child: Column(
          children: [
            Expanded(
              child: LayoutBuilder(
                builder: (context, box) {
                  // Side by side (the title, dots and message on the left, the pad on the right) whenever the window is wider than
                  // tall: on a phone on its side the title and the message then never scroll away while typing.
                  final side = box.maxWidth >= 560 && box.maxWidth > box.maxHeight;
                  if (side) {
                    final keyH = ((box.maxHeight - 32 - 4 * 12) / 4).clamp(40.0, 64.0);
                    return Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 820),
                        child: Row(
                          children: [
                            Expanded(
                              child: Center(
                                child: SingleChildScrollView(padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8), child: head),
                              ),
                            ),
                            const SizedBox(width: 16),
                            Flexible(
                              child: Padding(
                                padding: const EdgeInsets.fromLTRB(0, 16, 16, 16),
                                child: Center(child: SingleChildScrollView(child: pad(keyH))),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }
                  // Stacked: the keys take what the head leaves (about 190 high with the default text size), 40 to 64 each.
                  final keyH = ((box.maxHeight - 24 - 190 * context.textScale.clamp(1.0, 1.5) - 16 - 4 * 12) / 4).clamp(40.0, 64.0);
                  return Align(
                    alignment: Alignment.topCenter,
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 400),
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.fromLTRB(16, 24, 16, 16),
                        child: Column(
                          children: [
                            head,
                            const SizedBox(height: 8),
                            pad(keyH),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
