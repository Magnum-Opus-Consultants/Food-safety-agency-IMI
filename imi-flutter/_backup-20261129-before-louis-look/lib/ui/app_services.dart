// The one holder of the app's services. Screens read them with AppServices.of(context).
import 'package:material_ui/material_ui.dart';

import '../core/services.dart';
import '../security/owner.dart';
import '../update/app_updater.dart';

/// The key the PIN is kept under for this person (lib/security/owner.dart).
String pinOwner(Session? s) => ownerKeyOf(s) ?? s?.personId ?? '';

class AppServices extends InheritedWidget {
  final ImiServices imi;
  final PinService pin;
  final MorningRules rules;

  /// true when running on invented in-memory fakes (--dart-define=FAKE=1).
  final bool fake;

  /// The app update (lib/update/); null = no update checks (the fakes, tests, any platform but Android).
  final AppUpdater? updates;

  const AppServices({
    super.key,
    required this.imi,
    required this.pin,
    required this.rules,
    this.fake = false,
    this.updates,
    required super.child,
  });

  static AppServices of(BuildContext context) {
    final s = context.dependOnInheritedWidgetOfExactType<AppServices>();
    assert(s != null, 'AppServices missing above this widget');
    return s!;
  }

  @override
  bool updateShouldNotify(AppServices old) => imi != old.imi || pin != old.pin || rules != old.rules || updates != old.updates;
}

/// A plain bundle of the services, built by wiring.dart before runApp.
class ServiceBundle {
  final ImiServices imi;
  final PinService pin;
  final MorningRules rules;
  final bool fake;
  final AppUpdater? updates;
  const ServiceBundle({required this.imi, required this.pin, required this.rules, required this.fake, this.updates});
}
