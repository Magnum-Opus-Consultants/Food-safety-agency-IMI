// The update popup, as the FSA Inspector (Veritas) app's "Updating the app": shown by the home screen after a sign-in or an unlock
// when a newer version is published (AppUpdater.shouldOffer). One question, Later or Update now; the download runs in the popup with
// its progress; then the popup closes and Android's installer opens over the home screen, where the person confirms Android's one
// "Update" prompt. Nothing is lost: an update keeps the unsent work, the days and the PIN (lib/update/app_updater.dart, KEEPING THE
// DATA). The card on the home screen and in the sidebar stays as before.
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../update/app_updater.dart';
import '../theme/tokens.dart';
import 'update_card.dart' show startUpdate;

/// Shows the popup. When the download is done and checked, the popup closes first: Android's installer opens only over the home
/// screen with nothing on top of it (AppUpdater.safeToInstall).
Future<void> showUpdatePrompt(BuildContext context, AppUpdater updater) async {
  final nav = Navigator.of(context);
  final install = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (_) => UpdatePrompt(updater: updater),
  );
  if (install == true && nav.mounted) {
    await Future<void>.delayed(const Duration(milliseconds: 300)); // the popup's closing animation
    if (nav.mounted) await startUpdate(nav, updater);
  }
}

class UpdatePrompt extends StatefulWidget {
  final AppUpdater updater;
  const UpdatePrompt({super.key, required this.updater});
  @override
  State<UpdatePrompt> createState() => _UpdatePromptState();
}

class _UpdatePromptState extends State<UpdatePrompt> {
  /// Android's "Install unknown apps" switch for this app is off: the popup offers to open it (as the Veritas popup's Allow installs).
  bool _needsPermission = false;
  String? _note;

  AppUpdater get u => widget.updater;

  Future<void> _update() async {
    setState(() {
      _needsPermission = false;
      _note = null;
    });
    final step = await u.start();
    if (!mounted) return;
    switch (step) {
      case UpdateStep.needsPermission:
        setState(() => _needsPermission = true);
      case UpdateStep.waiting: // downloaded and checked: closes so the installer can open over the home screen
        Navigator.of(context).pop(true);
      case UpdateStep.installerOpened:
        Navigator.of(context).pop(false);
      case UpdateStep.nothing:
        Navigator.of(context).pop(false); // nothing newer any more
      case UpdateStep.busy:
      case UpdateStep.failed:
      case UpdateStep.cancelled:
        setState(() {}); // the popup shows the updater's words and Try again
    }
  }

  Future<void> _allow() async {
    final opened = await u.openInstallSettings();
    if (!mounted || opened) return;
    setState(() {
      _needsPermission = false;
      _note = 'Open Settings, Apps, IMI Inspector, Install unknown apps, and allow it. Then tap Try again.';
    });
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(listenable: u, builder: (context, _) => _dialog(context));

  Widget _dialog(BuildContext context) {
    final c = context.c;
    final info = u.info;
    final working = u.phase == UpdatePhase.downloading || u.phase == UpdatePhase.verifying;
    final failed = u.phase == UpdatePhase.failed;
    final pct = (u.progress * 100).round();
    final again = failed || _needsPermission || _note != null;
    return PopScope(
      canPop: false, // Later, Cancel or the download's end closes it, as the Veritas popup
      child: AlertDialog(
        key: const Key('update-prompt'),
        scrollable: true, // a small phone with large text, or a phone on its side: the words scroll, nothing is drawn over the buttons
        title: const Text('Updating the app'),
        content: SizedBox(
          width: 420,
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('A newer version of IMI Inspector is ready: ${info?.versionName ?? ''}.',
                key: const Key('update-prompt-version'), style: TextStyle(fontSize: 16, color: c.ink, height: 1.35)),
            if (info != null && info.notes.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(info.notes, maxLines: 4, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: minText, color: c.inkSoft)),
            ],
            const SizedBox(height: 10),
            Text(
              working
                  ? 'Downloading: keep this screen open.'
                  : 'It downloads here (${info?.sizeText ?? ''}). Your unsent work, your days and your PIN stay on this device.',
              style: TextStyle(fontSize: minText, color: c.muted, height: 1.35),
            ),
            if (working) ...[
              const SizedBox(height: 14),
              ClipRRect(
                borderRadius: BorderRadius.circular(99),
                child: LinearProgressIndicator(
                  key: const Key('update-prompt-progress'),
                  value: u.phase == UpdatePhase.verifying || u.progress == 0 ? null : u.progress,
                  minHeight: 6,
                  color: c.brand,
                  backgroundColor: c.line,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                u.phase == UpdatePhase.verifying ? 'Checking the download…' : (u.progress == 0 ? 'Starting…' : '$pct%'),
                key: const Key('update-prompt-status'),
                style: TextStyle(fontSize: minText, color: c.muted),
              ),
            ],
            if (failed && u.message != null) ...[
              const SizedBox(height: 12),
              Text(u.message!,
                  key: const Key('update-prompt-message'),
                  style: TextStyle(fontSize: minText, color: c.no, fontWeight: FontWeight.w600, height: 1.35)),
            ],
            if (_needsPermission) ...[
              const SizedBox(height: 12),
              Text('This device has not been allowed to install updates from IMI Inspector. Allow it once below, then tap Try again.',
                  key: const Key('update-prompt-permission'),
                  style: TextStyle(fontSize: minText, color: c.no, fontWeight: FontWeight.w600, height: 1.35)),
              const SizedBox(height: 10),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  key: const Key('update-prompt-allow'),
                  onPressed: _allow,
                  icon: const Icon(Icons.settings_outlined, size: 20),
                  label: const Text('Allow installs'),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, ImiSize.mid),
                    foregroundColor: c.brand,
                    backgroundColor: c.brandSoft,
                    side: BorderSide(color: c.brand, width: 2),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius)),
                  ),
                ),
              ),
            ],
            if (_note != null) ...[
              const SizedBox(height: 12),
              Text(_note!, style: TextStyle(fontSize: minText, color: c.no, fontWeight: FontWeight.w600, height: 1.35)),
            ],
          ]),
        ),
        actions: [
          if (working)
            TextButton(key: const Key('update-prompt-cancel'), onPressed: u.cancel, child: const Text('Cancel'))
          else
            TextButton(
              key: const Key('update-prompt-later'),
              onPressed: () {
                u.decline(); // not asked again for this version after an unlock; the card stays
                Navigator.of(context).pop(false);
              },
              child: const Text('Later'),
            ),
          FilledButton(
            key: const Key('update-prompt-go'),
            onPressed: working ? null : _update,
            child: Text(again ? 'Try again' : 'Update now'),
          ),
        ],
      ),
    );
  }
}
