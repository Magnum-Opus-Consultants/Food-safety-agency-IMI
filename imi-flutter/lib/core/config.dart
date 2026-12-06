/// App-wide settings. Invented data only on the test site. The site password (HTTP basic auth) in front of the sign-in was retired on
/// 27 Nov 2026: no such password is kept in the app or sent any more.
class ImiConfig {
  /// The server. Always the live site, except a TEST build made with `--dart-define=IMI_BASE_URL=...` (30 Nov 2026: the phone test of
  /// the office rebuild against the PC's local server through `adb reverse`). A published build never sets it.
  static const String baseUrl = String.fromEnvironment('IMI_BASE_URL', defaultValue: 'https://imi.fsa-pty.co.za');
  static const String gateUser = ''; // retired 27 Nov 2026 (no Basic header is sent)
  static const String gatePass = '';

  /// The version shown in the sidebar and sent with every sync, and the Android version code the update check compares with
  /// (lib/update/). The defaults MUST equal pubspec.yaml `version: <appVersion>+<appBuild>` (test/update/update_info_test.dart
  /// checks it). A newer build needs no edit: `build_release.ps1 -VersionName 0.2.1 -VersionCode 3` gives the same two values to
  /// Flutter (--build-name / --build-number: the APK's versionName / versionCode) and to this code (--dart-define IMI_VERSION_*).
  static const String appVersion = String.fromEnvironment('IMI_VERSION_NAME', defaultValue: '0.2.3');
  static const int appBuild = int.fromEnvironment('IMI_VERSION_CODE', defaultValue: 5);
}
