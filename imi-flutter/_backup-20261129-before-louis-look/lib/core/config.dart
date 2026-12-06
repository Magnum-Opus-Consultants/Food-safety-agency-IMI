/// App-wide settings. The test site is protected by a proxy password (HTTP basic auth) in front of the app's own sign-in;
/// the app sends it on every request so the user never sees it. Invented data only on this site.
class ImiConfig {
  static const String baseUrl = 'https://imi.fsa-pty.co.za';
  static const String gateUser = 'fsa';
  static const String gatePass = 's29oKBqbe05M';

  /// The version shown in the sidebar and sent with every sync, and the Android version code the update check compares with
  /// (lib/update/). The defaults MUST equal pubspec.yaml `version: <appVersion>+<appBuild>` (test/update/update_info_test.dart
  /// checks it). A newer build needs no edit: `build_release.ps1 -VersionName 0.2.1 -VersionCode 3` gives the same two values to
  /// Flutter (--build-name / --build-number: the APK's versionName / versionCode) and to this code (--dart-define IMI_VERSION_*).
  static const String appVersion = String.fromEnvironment('IMI_VERSION_NAME', defaultValue: '0.2.0');
  static const int appBuild = int.fromEnvironment('IMI_VERSION_CODE', defaultValue: 2);
}
