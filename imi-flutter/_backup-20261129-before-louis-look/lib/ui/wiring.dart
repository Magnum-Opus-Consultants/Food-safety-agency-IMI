// Builds the app's services: the real ones by default; --dart-define=FAKE=1 runs on invented in-memory data (FakeServices).
import 'dart:async';
import 'dart:io' show Platform;

import '../core/fake_services.dart';
import '../core/services.dart';
import '../rules/morning_rules.dart';
import '../security/pin_service.dart';
import '../sync/imi_services_impl.dart';
import '../update/app_updater.dart';
import '../update/update_platform.dart';
import 'app_services.dart';

const bool useFakes = bool.fromEnvironment('FAKE');

ServiceBundle buildServices({bool fake = useFakes}) {
  final real = fake ? null : ImiServicesImpl();
  final ImiServices imi = real ?? FakeServices();
  // After the last wrong PIN: forget the sign-in on this phone (outbox and days are kept); the PIN screen then goes to Sign in.
  final PinService pin = PinServiceImpl(onLockout: (_) => imi.localSignOut());
  const MorningRules rules = MorningRulesImpl();
  // The app update (Android only, real services only): the same pinned client and pass as the sync; it checks on the sync's own timer.
  AppUpdater? updates;
  if (real != null && Platform.isAndroid) {
    updates = AppUpdater(api: real.api, pass: () => real.pass, platform: const AndroidUpdatePlatform())..listenTo(real.syncStatus);
    unawaited(updates.cleanUp()); // the APK of the version now installed (or older) is not needed any more
  }
  return ServiceBundle(imi: imi, pin: pin, rules: rules, fake: fake, updates: updates);
}
