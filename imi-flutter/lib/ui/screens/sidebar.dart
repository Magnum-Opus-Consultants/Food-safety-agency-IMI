// The sidebar, as Veritas's: who is signed in at the top, Today and Sync, Sign out (with a confirm) and the version at the bottom.
// When a newer version of the app is published, the update card under Sync (an icon in the rail).
// A hamburger drawer on a phone; a permanent sidebar on a wide screen (see ImiScaffold.sidebar).
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/services.dart';
import '../../update/app_updater.dart';
import '../app_services.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart' show imiSidebarChoice;
import '../widgets/update_card.dart';
import 'guard.dart';
import 'sign_in_screen.dart';

String _initials(String name) {
  // Only real name words: "Ethan (practice)" -> "E", "Anna van Wyk" -> "AW". Brackets and punctuation are never initials.
  final words = name
      .replaceAll(RegExp(r'\([^)]*\)'), ' ')
      .split(RegExp(r'\s+'))
      .where((w) => w.isNotEmpty && RegExp(r'^[A-Za-zÀ-ÿ]').hasMatch(w))
      .toList();
  if (words.isEmpty) return '?';
  if (words.length == 1) return words.first.substring(0, 1).toUpperCase();
  return (words.first.substring(0, 1) + words.last.substring(0, 1)).toUpperCase();
}

const _roleNames = {
  'inspector': 'Meat inspector',
  'examiner': 'Meat examiner',
  'veterinarian': 'Veterinarian',
  'vet': 'Veterinarian',
  'arm': 'Assistant regional manager',
  'rm': 'Regional manager',
  'ho': 'Head office',
  'imi_manager': 'IMI manager',
};

String _roleText(List<String> roles) {
  if (roles.isEmpty) return 'Meat inspector';
  // Inspector first (this is the inspector's app), then the others, each in plain words: "Meat inspector · Head office".
  final sorted = [...roles]..sort((a, b) => (a == 'inspector' ? 0 : 1).compareTo(b == 'inspector' ? 0 : 1));
  return sorted.map((r) => _roleNames[r] ?? (r.replaceAll('_', ' ').trim().isEmpty ? r : r.replaceAll('_', ' '))).toSet().join(' · ');
}

/// Sign out, after a confirm. Work not yet sent stays on the device.
Future<void> confirmSignOut(BuildContext context) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('Sign out?'),
      content: const SingleChildScrollView(child: Text('Signing in again needs signal. Work not yet sent stays on this device.')),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Stay signed in')),
        FilledButton(key: const Key('sign-out-yes'), onPressed: () => Navigator.pop(c, true), child: const Text('Sign out')),
      ],
    ),
  );
  if (ok != true || !context.mounted) return;
  final nav = Navigator.of(context);
  final s = AppServices.of(context);
  final owner = s.imi.session == null ? null : pinOwner(s.imi.session);
  await guarded(context, () async {
    await s.imi.signOut();
    if (owner != null) await s.pin.clear(owner);
  });
  nav.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const SignInScreen()), (_) => false);
}

/// The sync line of the sidebar: (text, icon, colour).
(String, IconData, Color) _syncLine(ImiColors c, SyncStatus? s) => s == null
    ? ('Connecting…', Icons.sync, c.muted)
    : s.refused > 0
        ? ('${s.refused} not accepted by FSA', Icons.error_outline, c.no)
        : !s.online
            ? (s.pending > 0 ? 'No signal: ${s.pending} waiting' : 'No signal', Icons.cloud_off, c.warn)
            : s.pending > 0
                ? ('${s.pending} waiting to send', Icons.cloud_upload_outlined, c.warn)
                : ('All sent', Icons.cloud_done_outlined, c.brand);

class ImiSidebar extends StatelessWidget {
  /// True when shown as a permanent sidebar (no drawer to close).
  final bool permanent;
  const ImiSidebar({super.key, this.permanent = false});

  /// Below this width the permanent sidebar shows the icon rail; from it, the full sidebar (laid out at its full 288 and
  /// faded in), so nothing is squeezed while the width animates.
  static const double railBelow = 180;

  @override
  Widget build(BuildContext context) {
    final imi = AppServices.of(context).imi;
    // Rebuilt on every sync event: the name and roles are refreshed from the server after a sync.
    return StreamBuilder<SyncStatus>(
      stream: imi.syncStatus,
      initialData: imi.lastSyncStatus,
      builder: (context, snap) {
        if (!permanent) {
          return Drawer(
            backgroundColor: context.c.surface,
            surfaceTintColor: Colors.transparent,
            shape: const RoundedRectangleBorder(),
            child: _full(context, imi, snap.data, collapsible: false),
          );
        }
        return LayoutBuilder(builder: (context, box) {
          final w = box.maxWidth;
          if (w < railBelow) return _rail(context, imi, snap.data);
          final t = ((w - railBelow) / (ImiSize.sidebarFull - railBelow)).clamp(0.0, 1.0);
          return ClipRect(
            child: OverflowBox(
              alignment: Alignment.topLeft,
              minWidth: ImiSize.sidebarFull,
              maxWidth: ImiSize.sidebarFull,
              child: Opacity(
                opacity: t,
                child: Material(color: context.c.surface, child: _full(context, imi, snap.data, collapsible: true)),
              ),
            ),
          );
        });
      },
    );
  }

  Widget _toggle(BuildContext context, {required bool collapsed}) => IconButton(
        key: const Key('sidebar-toggle'),
        tooltip: collapsed ? 'Expand menu' : 'Collapse menu',
        icon: Icon(collapsed ? Icons.keyboard_double_arrow_right : Icons.keyboard_double_arrow_left, color: context.c.muted),
        onPressed: () => imiSidebarChoice.value = !collapsed,
      );

  void _close(BuildContext context) {
    final s = Scaffold.maybeOf(context);
    if (s != null && s.isDrawerOpen) s.closeDrawer();
  }

  /// The full sidebar: who is signed in, Today and Sync (these scroll on a short screen), Sign out and the version pinned below.
  Widget _full(BuildContext context, ImiServices imi, SyncStatus? status, {required bool collapsible}) {
    final c = context.c;
    final updates = AppServices.of(context).updates;
    final session = imi.session;
    final name = session?.displayName ?? '';
    final (text, icon, col) = _syncLine(c, status);
    return SafeArea(
      child: Column(children: [
        Expanded(
          child: ListView(padding: EdgeInsets.zero, children: [
            Container(
              decoration: BoxDecoration(border: Border(bottom: BorderSide(color: c.line))),
              padding: EdgeInsets.fromLTRB(16, 18, collapsible ? 4 : 16, 16),
              child: Row(children: [
                _avatar(context, name),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(name.isEmpty ? 'IMI Inspector' : name,
                        key: const Key('sidebar-name'),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: c.ink, fontSize: 17, fontWeight: FontWeight.w800, height: 1.25)),
                    const SizedBox(height: 2),
                    Text(_roleText(session?.roles ?? const []),
                        key: const Key('sidebar-role'),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: c.brand, fontSize: minText, fontWeight: FontWeight.w600, height: 1.3)),
                  ]),
                ),
                if (collapsible) _toggle(context, collapsed: false),
              ]),
            ),
            const SizedBox(height: 8),
            ListTile(
              key: const Key('sidebar-today'),
              leading: Icon(Icons.today_outlined, color: c.brand),
              title: Text('Today', style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
              subtitle: const Text('Your abattoirs', maxLines: 1, overflow: TextOverflow.ellipsis),
              selected: true,
              selectedTileColor: c.brandSoft,
              onTap: () {
                _close(context);
                Navigator.of(context).popUntil((r) => r.isFirst);
              },
            ),
            ListTile(
              key: const Key('sidebar-sync'),
              leading: Icon(icon, color: col),
              title: Text('Sync', style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
              subtitle: Text('$text · tap to send now',
                  maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(color: col == c.brand ? c.muted : col)),
              onTap: () => imi.syncNow().catchError((_) {}),
            ),
            if (updates != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 4, 12, 0),
                child: UpdateCard(updater: updates, compact: true, beforeStart: () => _close(context)),
              ),
          ]),
        ),
        Divider(height: 1, color: c.line),
        ListTile(
          key: const Key('sign-out'),
          leading: Icon(Icons.logout, color: c.brand),
          title: Text('Sign out',
              maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontWeight: FontWeight.w700, color: c.brand)),
          onTap: () {
            // The navigator's context outlives the drawer, which is gone once it closes.
            final navContext = Navigator.of(context).context;
            _close(context);
            confirmSignOut(navContext);
          },
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 2, 12, 12),
          child: Text('Version ${ImiConfig.appVersion}',
              maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: minText, color: c.muted)),
        ),
      ]),
    );
  }

  Widget _avatar(BuildContext context, String name) {
    final c = context.c;
    return Container(
      width: 40,
      height: 40,
      alignment: Alignment.center,
      decoration: BoxDecoration(color: c.brandFill, shape: BoxShape.circle),
      // The initials never grow past the circle, whatever the text size setting.
      child: MediaQuery.withClampedTextScaling(
        maxScaleFactor: 1.15,
        child: Text(_initials(name), style: TextStyle(color: c.brandInk, fontSize: 16, fontWeight: FontWeight.w800)),
      ),
    );
  }

  /// The collapsed sidebar: a slim rail of centred icons (each with a tooltip), the expand button on top, Sign out pinned below.
  Widget _rail(BuildContext context, ImiServices imi, SyncStatus? status) {
    final c = context.c;
    final updates = AppServices.of(context).updates;
    final session = imi.session;
    final name = session?.displayName ?? '';
    Widget item(Key key, IconData icon, String tip, Color color, VoidCallback onTap, {bool selected = false}) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Center(
            child: Tooltip(
              message: tip,
              child: Material(
                color: selected ? c.brandSoft : Colors.transparent,
                borderRadius: BorderRadius.circular(10),
                child: InkWell(
                  key: key,
                  borderRadius: BorderRadius.circular(10),
                  onTap: onTap,
                  child: SizedBox(width: 52, height: 48, child: Icon(icon, color: color)),
                ),
              ),
            ),
          ),
        );
    final (tip, icon, col) = _syncLine(c, status);
    return Material(
      color: c.surface,
      child: SafeArea(
        child: Column(children: [
          Expanded(
            child: ListView(padding: EdgeInsets.zero, children: [
              const SizedBox(height: 10),
              Center(
                child: Tooltip(
                  message: [if (name.isNotEmpty) name, _roleText(session?.roles ?? const [])].join('\n'),
                  child: _avatar(context, name),
                ),
              ),
              Center(child: _toggle(context, collapsed: true)),
              Divider(height: 1, color: c.line),
              const SizedBox(height: 6),
              item(const Key('sidebar-today'), Icons.today_outlined, 'Today: your abattoirs', c.brand,
                  () => Navigator.of(context).popUntil((r) => r.isFirst),
                  selected: true),
              item(const Key('sidebar-sync'), icon, 'Sync: $tip · tap to send now', col, () => imi.syncNow().catchError((_) {})),
              if (updates != null)
                ListenableBuilder(
                  listenable: updates,
                  builder: (context, _) {
                    final info = updates.info;
                    if (info == null) return const SizedBox.shrink();
                    final tip = switch (updates.phase) {
                      UpdatePhase.downloading => 'Downloading the update (${(updates.progress * 100).round()}%)',
                      UpdatePhase.verifying => 'Checking the download…',
                      UpdatePhase.ready => 'The update is downloaded: tap to install',
                      _ => 'A new version (${info.versionName}) is available: tap to update',
                    };
                    final busy = updates.phase == UpdatePhase.downloading || updates.phase == UpdatePhase.verifying;
                    return item(const Key('sidebar-update'), Icons.system_update, tip, c.brand,
                        () => busy ? null : startUpdate(Navigator.of(context), updates),
                        selected: true);
                  },
                ),
            ]),
          ),
          Divider(height: 1, color: c.line),
          const SizedBox(height: 4),
          item(const Key('sign-out'), Icons.logout, 'Sign out', c.brand, () => confirmSignOut(Navigator.of(context).context)),
          const SizedBox(height: 8),
        ]),
      ),
    );
  }
}
