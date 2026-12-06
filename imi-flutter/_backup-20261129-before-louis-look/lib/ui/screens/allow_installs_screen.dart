// Android 8+ asks once whether an app may install updates. Shown when Update is tapped and that is still off: what to switch on, a
// button to the setting, and, once it is on (checked when the person comes back), Update.
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../update/app_updater.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';

class AllowInstallsScreen extends StatefulWidget {
  final AppUpdater updater;
  const AllowInstallsScreen({super.key, required this.updater});
  @override
  State<AllowInstallsScreen> createState() => _AllowInstallsScreenState();
}

class _AllowInstallsScreenState extends State<AllowInstallsScreen> with WidgetsBindingObserver {
  bool _allowed = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Back from Android's settings: is it on now?
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_recheck());
  }

  Future<void> _recheck() async {
    final ok = await widget.updater.canInstall();
    if (mounted && ok != _allowed) setState(() => _allowed = ok);
  }

  Widget _step(int n, String text) {
    final c = context.c;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Container(
          width: 28,
          height: 28,
          alignment: Alignment.center,
          decoration: BoxDecoration(color: c.brandSoft, shape: BoxShape.circle, border: Border.all(color: c.brand)),
          child: MediaQuery.withClampedTextScaling(
              maxScaleFactor: 1.15, child: Text('$n', style: TextStyle(color: c.brand, fontWeight: FontWeight.w800, fontSize: 14))),
        ),
        const SizedBox(width: 12),
        Expanded(
            child: Padding(
                padding: const EdgeInsets.only(top: 2), child: Text(text, style: TextStyle(color: c.ink, fontSize: 16, height: 1.35)))),
      ]),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    Widget go(bool full) => _allowed
        ? BigButton('Update', key: const Key('allow-update'), icon: Icons.system_update_alt, expand: full, onPressed: () => Navigator.pop(context, true))
        : BigButton('Open settings',
            key: const Key('allow-open-settings'),
            icon: Icons.settings_outlined,
            expand: full,
            onPressed: () => unawaited(widget.updater.openInstallSettings()));
    Widget notNow(bool full) => MidButton('Not now', key: const Key('allow-not-now'), fill: full, onPressed: () => Navigator.pop(context, false));
    return ImiScaffold(
      title: 'Allow updates',
      body: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Allow IMI Inspector to install updates',
            key: const Key('allow-title'), style: TextStyle(color: c.ink, fontSize: 20, fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text('Switch on "Allow from this source", then come back and tap Update again.',
            key: const Key('allow-text'), style: TextStyle(color: c.inkSoft, fontSize: 16, height: 1.4)),
        const SizedBox(height: 4),
        const Small('Android asks this once, because IMI Inspector does not come from the Play Store.'),
        const SizedBox(height: 14),
        ImiCard(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            _step(1, 'Tap Open settings.'),
            _step(2, 'Switch on "Allow from this source".'),
            _step(3, 'Come back to IMI Inspector and tap Update again.'),
          ]),
        ),
        if (_allowed)
          const Notice(NoticeKind.ok,
              key: Key('allow-done'), icon: Icons.check_circle_outline, text: 'Allowed. Tap Update to install the new version.'),
        const SizedBox(height: 6),
        LayoutBuilder(
          builder: (context, box) => box.maxWidth < ImiSize.compact
              ? Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [go(true), const SizedBox(height: 10), notNow(true)])
              : Row(mainAxisAlignment: MainAxisAlignment.end, children: [notNow(false), const SizedBox(width: 12), go(false)]),
        ),
        const SizedBox(height: 16),
        const Small('Updating keeps everything on this device: unsent work, your days, your sign-in and your PIN.'),
      ]),
    );
  }
}
