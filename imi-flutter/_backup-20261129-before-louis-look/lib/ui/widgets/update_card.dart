// "A new version is available": the card on the home screen and in the sidebar (the update itself: lib/update/app_updater.dart).
// Built from the app's own Notice and buttons; it shows nothing when there is no newer version, and it never blocks anything.
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../update/app_updater.dart';
import '../../update/update_info.dart';
import '../screens/allow_installs_screen.dart';
import '../theme/tokens.dart';
import 'common.dart';

/// A tap on Update: Android's "may install updates" first (the Allow screen, once), then the download, the check and Android's
/// installer, whose one "Update" prompt the person confirms.
Future<void> startUpdate(NavigatorState nav, AppUpdater u) async {
  final step = await u.start();
  if (step != UpdateStep.needsPermission || !nav.mounted) return;
  final again = await nav.push<bool>(MaterialPageRoute(builder: (_) => AllowInstallsScreen(updater: u)));
  if (again == true) await u.start();
}

class UpdateCard extends StatelessWidget {
  final AppUpdater updater;

  /// The sidebar's narrower card: buttons the full width, the notes cut to 3 lines.
  final bool compact;

  /// Called before an update starts (the drawer closes).
  final VoidCallback? beforeStart;

  const UpdateCard({super.key, required this.updater, this.compact = false, this.beforeStart});

  @override
  Widget build(BuildContext context) => ListenableBuilder(listenable: updater, builder: (context, _) => _card(context));

  Widget _card(BuildContext context) {
    final info = updater.info;
    if (info == null) return const SizedBox.shrink();
    final c = context.c;
    final k = compact ? 'sidebar-update' : 'update';
    void go() {
      final nav = Navigator.of(context); // the navigator outlives a closing drawer
      beforeStart?.call();
      unawaited(startUpdate(nav, updater));
    }

    Widget primary(String label, {IconData icon = Icons.system_update_alt}) =>
        BigButton(label, key: Key('$k-go'), icon: icon, expand: compact, onPressed: go);
    Widget line(String text, {Key? key, Color? color, FontWeight weight = FontWeight.w500}) =>
        Padding(padding: const EdgeInsets.only(top: 4), child: Text(text, key: key, style: TextStyle(color: color ?? c.inkSoft, fontWeight: weight)));
    Widget bar(double? value) => Padding(
          padding: const EdgeInsets.only(top: 10, bottom: 2),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(99),
            child: LinearProgressIndicator(key: Key('$k-progress'), value: value, minHeight: 6, color: c.brand, backgroundColor: c.line),
          ),
        );

    final controls = <Widget>[];
    switch (updater.phase) {
      case UpdatePhase.none:
      case UpdatePhase.available:
        if (!compact) controls.add(line('${info.sizeText}. Your unsent work, your days and your PIN stay on this device.', color: c.muted, weight: FontWeight.w400));
        controls.addAll([const SizedBox(height: 10), primary('Update')]);
      case UpdatePhase.failed:
        controls.addAll([
          line(updater.message ?? updateNoSignalText, key: Key('$k-message'), color: c.no, weight: FontWeight.w600),
          const SizedBox(height: 10),
          primary('Try again', icon: Icons.refresh),
        ]);
      case UpdatePhase.downloading:
        controls.addAll([
          bar(updater.progress),
          line('Downloading the update: ${megabytes(updater.received)} of ${info.sizeText}', key: Key('$k-status')),
          const SizedBox(height: 10),
          MidButton('Cancel', key: Key('$k-cancel'), icon: Icons.close, fill: compact, onPressed: updater.cancel),
        ]);
      case UpdatePhase.verifying:
        controls.addAll([bar(null), line('Checking the download…', key: Key('$k-status'))]);
      case UpdatePhase.ready:
        controls.addAll([
          line(updater.message ?? 'The update is downloaded and checked.', key: Key('$k-message')),
          const SizedBox(height: 10),
          primary('Install the update', icon: Icons.install_mobile),
        ]);
    }

    return Notice(
      NoticeKind.live,
      key: Key('$k-card'),
      icon: Icons.system_update,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('A new version (${info.versionName}) is available',
            key: Key('$k-title'), style: TextStyle(fontWeight: FontWeight.w800, fontSize: compact ? minText : 16, color: c.brand)),
        if (info.notes.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Text(info.notes,
                key: Key('$k-notes'),
                maxLines: compact ? 3 : 6,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: c.ink, fontWeight: FontWeight.w400)),
          ),
        ...controls,
      ]),
    );
  }
}
