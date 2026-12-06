// Fakes for the app update tests: the two files on a fake server (through the app's own ApiClient over MockClient, no network) and
// the Android side (installer, "Allow from this source"). INVENTED DATA ONLY.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/update/app_updater.dart';
import 'package:imi_inspector/update/update_platform.dart';

const testBase = 'https://imi.test.invalid';

/// An "APK" of [n] bytes (any bytes do: only the size and the SHA-256 are checked on the phone).
Uint8List fakeApk(int n, [int seed = 7]) {
  final b = Uint8List(n);
  for (var i = 0; i < n; i++) {
    b[i] = (i * 31 + seed) & 0xff;
  }
  return b;
}

String sha256Hex(List<int> bytes) => sha256.convert(bytes).toString();

/// app-latest.json announcing [apk].
Map<String, dynamic> latestFor(List<int> apk, {int code = 3, String name = '0.2.1', String? notes = 'Test update'}) => {
      'version_name': name,
      'version_code': code,
      'size': apk.length,
      'sha256': sha256Hex(apk),
      'notes': ?notes,
    };

class FakeUpdatePlatform implements UpdatePlatform {
  int? versionCode = 2;
  bool allowed = true;
  bool installOk = true;
  final List<String> installs = [];
  int settingsOpened = 0;

  @override
  Future<int?> installedVersionCode() async => versionCode;
  @override
  Future<bool> canInstall() async => allowed;
  @override
  Future<bool> openInstallSettings() async {
    settingsOpened++;
    return true;
  }

  @override
  Future<bool> install(String apkPath) async {
    installs.add(apkPath);
    return installOk;
  }
}

class FakeUpdateServer {
  /// The body of app-latest.json: a Map/List is sent as JSON, a String as it is.
  Object? latest;
  int latestStatus = 200;
  Map<String, String> latestHeaders = const {};

  List<int> apk = const [];
  int apkStatus = 200;

  /// The Content-Length sent with the APK (null = none, as with chunked transfer).
  int? apkLength;

  /// When set, the APK body comes from here (the test feeds it); else [apk] in 64 KB pieces.
  StreamController<List<int>>? apkFeed;

  /// true: no answer at all (no signal).
  bool offline = false;

  final List<http.BaseRequest> requests = [];
  int get latestCalls => requests.where((r) => r.url.path == ApiClient.appLatestPath).length;
  int get apkCalls => requests.where((r) => r.url.path == ApiClient.appUpdatePath).length;

  late final http.Client client = MockClient.streaming((req, body) async {
    requests.add(req);
    if (offline) throw const SocketException('no signal (test)');
    if (req.url.path == ApiClient.appLatestPath) {
      final text = latest is String ? latest as String : jsonEncode(latest);
      return http.StreamedResponse(Stream.value(utf8.encode(text)), latestStatus, headers: latestHeaders);
    }
    if (req.url.path == ApiClient.appUpdatePath) {
      final feed = apkFeed;
      final Stream<List<int>> s = feed != null
          ? feed.stream
          : Stream.fromIterable([for (var i = 0; i < apk.length; i += 65536) apk.sublist(i, i + 65536 > apk.length ? apk.length : i + 65536)]);
      return http.StreamedResponse(s, apkStatus, contentLength: apkLength);
    }
    return http.StreamedResponse(Stream.value(utf8.encode('{"detail":"not found"}')), 404);
  });

  ApiClient get api => ApiClient(client: client, baseUrl: testBase);
}

AppUpdater makeUpdater(FakeUpdateServer server, FakeUpdatePlatform platform, Directory cache,
        {String? pass = 'pass-1', DateTime Function()? now, Duration stall = const Duration(seconds: 60), bool safe = true}) =>
    AppUpdater(
      api: server.api,
      pass: () => pass,
      platform: platform,
      cacheDir: () async => cache,
      now: now,
      builtVersionCode: 2,
      stallTimeout: stall,
    )..safeToInstall = () => safe;
