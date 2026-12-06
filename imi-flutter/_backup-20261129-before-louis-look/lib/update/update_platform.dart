// The Android side of the app update: a small MethodChannel to MainActivity.kt (android/app/src/main/kotlin/.../MainActivity.kt).
//   versionCode          the installed app's version code (PackageManager), the truth the update check compares with
//   canInstall           may this app hand an APK to Android's installer? (Android 8+: "Allow from this source", once)
//   openInstallSettings  that setting's page for this app (Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)
//   install              ACTION_VIEW of the downloaded APK through the FileProvider (only files in <cache>/updates/); Android then
//                        shows its own "Update" prompt, which the person confirms. The app never installs anything silently.
import 'package:flutter/services.dart';

abstract class UpdatePlatform {
  /// The installed version code; null when not known (then ImiConfig.appBuild is used).
  Future<int?> installedVersionCode();
  Future<bool> canInstall();
  Future<bool> openInstallSettings();

  /// true when Android's installer was opened for [apkPath].
  Future<bool> install(String apkPath);
}

class AndroidUpdatePlatform implements UpdatePlatform {
  static const MethodChannel channel = MethodChannel('za.co.fsapty.imi_inspector/updates');
  const AndroidUpdatePlatform();

  Future<T?> _call<T>(String method, [Object? args]) async {
    try {
      return await channel.invokeMethod<T>(method, args);
    } on PlatformException {
      return null;
    } on MissingPluginException {
      return null;
    }
  }

  @override
  Future<int?> installedVersionCode() async {
    final v = await _call<Object>('versionCode');
    return v is int && v > 0 ? v : null;
  }

  @override
  Future<bool> canInstall() async => await _call<bool>('canInstall') ?? false;

  @override
  Future<bool> openInstallSettings() async => await _call<bool>('openInstallSettings') ?? false;

  @override
  Future<bool> install(String apkPath) async => await _call<bool>('install', {'path': apkPath}) ?? false;
}
