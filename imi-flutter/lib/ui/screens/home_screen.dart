// Home: today's day per assigned abattoir ("Open today's day"), earlier days on this device, sync status; the sidebar holds Sign out.
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../../update/app_updater.dart';
import '../app_services.dart';
import '../model.dart';
import '../theme/tokens.dart';
import '../widgets/common.dart';
import '../widgets/update_card.dart';
import '../widgets/update_prompt.dart';
import '../words.dart';
import 'day_screen.dart';
import 'guard.dart';
import 'sidebar.dart';
import 'sign_in_screen.dart';
import '../../core/perf_counters.dart';

String dayStateText(DayView v) {
  if (v.closed) return 'Submitted${v.closedAt != null ? ' at ${hhmm(v.closedAt)}' : ''}';
  final may = v.latestMay;
  if (may == null) return v.started ? 'Morning in progress' : 'Not started';
  if (v.stale) return 'Out of date: record the decision again';
  return may ? 'Slaughter MAY commence (${hhmm(v.latest?['at'])})' : 'Slaughter may NOT commence (${hhmm(v.latest?['at'])})';
}

class HomeScreen extends StatefulWidget {
  /// true right after a sign-in with the password (the PIN was just chosen): the update popup then asks even for a version the
  /// person answered "Later" to; false after an unlock with the PIN.
  final bool freshSignIn;
  const HomeScreen({super.key, this.freshSignIn = false});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  List<AbattoirRef>? _abs;
  List<DayRecord> _days = const [];
  List<Map<String, dynamic>> _needs = const [];
  String? _error;
  bool _opening = false;
  StreamSubscription<SyncStatus>? _syncSub;
  bool _loading = false;
  bool _again = false;

  /// The services' dataRevision at the start of the last read that succeeded (null = not known).
  int? _readRev;

  /// false while another full screen covers this one (a day is open): sync events are then not read until it shows again.
  bool _onstage = true;
  bool _missed = false;

  /// The app update (null = none): this screen is shown after every sign-in and unlock, so it asks for a check, and it is the one
  /// place where Android's installer may open (see [_safeToInstall]).
  AppUpdater? _updater;
  ModalRoute<dynamic>? _route;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_abs == null && _error == null) _load();
    // After a sync the data layer refreshes the name, roles and abattoirs on the device: read them again (device reads only).
    _syncSub ??= AppServices.of(context).imi.syncStatus.listen((_) => _onSync());
    _route = ModalRoute.of(context);
    final u = AppServices.of(context).updates;
    if (u != _updater) {
      final old = _updater;
      if (old != null && old.safeToInstall == _safeToInstall) old.safeToInstall = null;
      _updater = u;
      if (u != null) {
        u.safeToInstall = _safeToInstall;
        unawaited(_checkAndOffer(u)); // after sign-in or unlock
      }
    }
  }

  bool _offered = false;

  /// The check after a sign-in or an unlock; a newer version is then also offered in the popup (as the Veritas app), once, and only
  /// while this screen is in front with nothing over it.
  Future<void> _checkAndOffer(AppUpdater u) async {
    await u.checkSoon();
    if (_offered || !mounted || !(_route?.isCurrent ?? false)) return;
    if (!await u.shouldOffer(freshSignIn: widget.freshSignIn)) return;
    if (_offered || !mounted || !(_route?.isCurrent ?? false)) return;
    _offered = true;
    await showUpdatePrompt(context, u);
  }

  /// Android's installer may open only over this screen with nothing on top of it (no day, Morning or signature screen, no dialog,
  /// no sheet: each of those is a route above this one) and with the app in the foreground (null: not reported yet, as in tests).
  bool _safeToInstall() {
    final life = WidgetsBinding.instance.lifecycleState;
    return mounted && (_route?.isCurrent ?? false) && (life == null || life == AppLifecycleState.resumed);
  }

  /// A sync status: read again, unless nothing changed since the last read (dataRevision) or a day screen covers this one (then the
  /// read is done when this screen shows again).
  void _onSync() {
    if (!mounted || _abs == null) return;
    if (!_onstage) {
      _missed = true;
      return;
    }
    final r = AppServices.of(context).imi.dataRevision;
    if (r != null && r == _readRev && !_loading) return;
    _load();
  }

  void _stageChanged(bool on) {
    _onstage = on;
    if (on && _missed) {
      _missed = false;
      Future.microtask(_onSync); // reads after this frame's build; setState comes after the reads
    }
  }

  @override
  void dispose() {
    _syncSub?.cancel();
    final u = _updater;
    if (u != null && u.safeToInstall == _safeToInstall) u.safeToInstall = null;
    super.dispose();
  }

  Future<void> _load() async {
    // One read at a time; events during a read ask for one more read after it.
    if (_loading) {
      _again = true;
      return;
    }
    _loading = true;
    try {
      await _read();
    } finally {
      _loading = false;
    }
    if (_again && mounted) {
      _again = false;
      await _load();
    }
  }

  Future<void> _read() async {
    final imi = AppServices.of(context).imi;
    final rev = imi.dataRevision;
    try {
      final abs = await imi.abattoirs();
      final days = await imi.days();
      List<Map<String, dynamic>> needs = const [];
      try {
        needs = await imi.notAccepted();
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _needs = needs;
        _abs = abs;
        _days = days;
        _error = null;
      });
      _readRev = rev;
    } on ImiException catch (e) {
      if (isAuthRefusal(e.code) && mounted) {
        Navigator.of(context).pushAndRemoveUntil(
            MaterialPageRoute(builder: (_) => const SignInScreen(message: 'Sign in again (needs signal).')), (_) => false);
        return;
      }
      if (mounted) setState(() => _error = plainError(e));
    } catch (e) {
      if (mounted) setState(() => _error = plainError(e));
    }
  }

  Future<void> _open(AbattoirRef a) async {
    if (_opening) return;
    setState(() => _opening = true);
    final imi = AppServices.of(context).imi;
    final rec = await guarded(context, () => imi.openDay(a.id, todaySa()));
    if (!mounted) return;
    setState(() => _opening = false);
    if (rec != null) await _go(rec);
  }

  Future<void> _go(DayRecord rec) async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => DayScreen(recordId: rec.recordId)));
    if (mounted) _load();
  }

  @override
  Widget build(BuildContext context) {
    assert(PerfCounters.bump('build.Home'));
    final s = AppServices.of(context);
    final c = context.c;
    final today = todaySa();
    final name = s.imi.session?.displayName ?? '';
    return OnstageProbe(onChanged: _stageChanged, child: ImiScaffold(
      title: 'Today',
      maxWidth: ImiSize.maxWide,
      sidebar: ImiSidebar(permanent: context.wide),
      actions: const [SyncChip()],
      body: _abs == null
          ? (_error != null
              ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Notice(NoticeKind.alert, text: _error),
                  MidButton('Try again', onPressed: _load),
                ])
              : const Padding(padding: EdgeInsets.all(48), child: Center(child: CircularProgressIndicator())))
          : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (name.isNotEmpty)
                Text('Welcome, $name', key: const Key('welcome'), style: TextStyle(color: c.ink, fontSize: 20, fontWeight: FontWeight.w800)),
              Text(today, style: TextStyle(color: c.muted, fontSize: minText)),
              const SizedBox(height: 8),
              if (_needs.isNotEmpty) _notAccepted(),
              if (s.updates != null) UpdateCard(updater: s.updates!),
              const SectionTitle('Your abattoirs'),
              if (_abs!.isEmpty)
                const Notice(NoticeKind.note, text: 'No abattoir is assigned to you yet. Call the regional manager.')
              else
                const Padding(padding: EdgeInsets.only(bottom: 10), child: Small("Open today's day to start the morning inspection.")),
              LayoutBuilder(builder: (context, box) {
                // 1, 2 or 3 columns by the room there is: a card never gets narrower than about 300 (more with larger text).
                final minCard = 300 * context.textScale.clamp(1.0, 2.0);
                final cols = ((box.maxWidth + 12) / (minCard + 12)).floor().clamp(1, 3);
                // Rows of [cols] cards of equal height, so the buttons line up.
                final abs = _abs!;
                return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  for (var i = 0; i < abs.length; i += cols)
                    IntrinsicHeight(
                      child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        for (var j = i; j < i + cols; j++) ...[
                          if (j > i) const SizedBox(width: 12),
                          Expanded(child: j < abs.length ? _abattoirCard(abs[j], today) : const SizedBox.shrink()),
                        ],
                      ]),
                    ),
                ]);
              }),
              const Small("Non-conformances can be raised at any time. Each day's record must reach FSA by 10:00 the next morning."),
              ..._earlier(today),
            ]),
    ));
  }

  /// Messages FSA refused: shown plainly until the person says he has read them (a stop that was NOT sent stays).
  Widget _notAccepted() {
    final imi = AppServices.of(context).imi;
    return Notice(
      NoticeKind.alert,
      key: const Key('not-accepted'),
      icon: Icons.error_outline,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Not accepted by FSA (${_needs.length})', style: const TextStyle(fontWeight: FontWeight.w800)),
        for (final n in _needs)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text('• ${(n['sentence'] ?? reasonText[n['reason_code']] ?? n['reason_code'] ?? '').toString()}'
                '${n['notSent'] == true ? ' (not sent: call the regional manager)' : ''}',
                style: const TextStyle(fontWeight: FontWeight.w500)),
          ),
        const SizedBox(height: 8),
        MidButton('I have read these', key: const Key('not-accepted-clear'), color: context.c.no, borderColor: context.c.noLine, onPressed: () async {
          await guarded(context, imi.clearNotAccepted);
          if (mounted) _load();
        }),
      ]),
    );
  }

  Widget _abattoirCard(AbattoirRef a, String today) {
    final c = context.c;
    DayRecord? todayRec;
    for (final d in _days) {
      if (d.abattoirId == a.id && d.date == today) {
        todayRec = d;
        break;
      }
    }
    final v = todayRec == null ? null : DayView(todayRec);
    final (level, word) = v == null
        ? ('none', 'Not started')
        : v.closed
            ? ('ok', 'Done')
            : v.latestMay == false
                ? ('fail', 'Not in order')
                : ('warn', 'In progress');
    return ImiCard(
      key: Key('ab-${a.code}'),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: Text(a.code, style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: c.brand))),
          LevelBadge(level, text: word),
        ]),
        const SizedBox(height: 2),
        Text(a.name, style: TextStyle(fontSize: 16, color: c.ink)),
        Small(a.speciesGroup == 'poultry' ? 'Poultry' : 'Red meat'),
        if (v != null) ...[
          const SizedBox(height: 6),
          Text(dayStateText(v), style: TextStyle(fontSize: minText, fontWeight: FontWeight.w600, color: v.latestMay == false ? c.no : c.inkSoft)),
        ],
        const SizedBox(height: 12),
        const Spacer(),
        BigButton(
          v == null ? "Open today's day" : (v.closed ? "View today's day" : "Continue today's day"),
          key: Key('open-${a.code}'),
          expand: true,
          onPressed: _opening ? null : () => todayRec != null ? _go(todayRec) : _open(a),
        ),
      ]),
    );
  }

  List<Widget> _earlier(String today) {
    final older = _days.where((d) => d.date != today).toList();
    if (older.isEmpty) return const [];
    final abName = {for (final a in _abs!) a.id: a.code};
    return [
      const SizedBox(height: 8),
      const SectionTitle('Earlier days on this device'),
      for (final d in older)
        Container(
          constraints: const BoxConstraints(maxWidth: 720),
          padding: const EdgeInsets.only(bottom: 8),
          child: Material(
            color: context.c.surface,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(ImiSize.radius), side: BorderSide(color: context.c.line)),
            clipBehavior: Clip.antiAlias,
            child: ListTile(
              title: Text('${abName[d.abattoirId] ?? DayView(d).abattoirCode}, ${d.date}'),
              subtitle: Text(dayStateText(DayView(d))),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => _go(d),
            ),
          ),
        ),
    ];
  }
}
