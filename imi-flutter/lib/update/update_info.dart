// What https://imi.fsa-pty.co.za/download/app-latest.json says about the newest app, checked field by field. Anything that is not a
// complete, sensible answer is "no update info" (null): the app then simply tries again later. Never throws.
//
//   {"version_name":"0.2.1","version_code":3,"size":68886159,"sha256":"<64 hex>","notes":"What's new, one or two short lines"}

/// No real APK of this app comes near this; a bigger "size" is a mistake on the server, not an update.
const int maxApkBytes = 400 * 1024 * 1024;

/// The longest notes shown (the rest is cut): the banner stays a banner.
const int maxNotesChars = 400;

final RegExp _versionName = RegExp(r'^[0-9A-Za-z][0-9A-Za-z.+\-]{0,31}$');
final RegExp _sha256Hex = RegExp(r'^[0-9a-fA-F]{64}$');

class UpdateInfo {
  final String versionName; // shown: "A new version (0.2.1) is available"
  final int versionCode; // compared with the installed app's Android version code
  final int size; // bytes of the APK
  final String sha256; // lower-case hex of the APK's SHA-256
  final String notes; // may be empty

  const UpdateInfo({required this.versionName, required this.versionCode, required this.size, required this.sha256, this.notes = ''});

  /// The decoded JSON of app-latest.json, or null when anything is missing or wrong. `notes` may be left out (no notes); every other
  /// field is required, with its JSON type (a version code "3" in quotes, or 3.0, is not one).
  static UpdateInfo? parse(Object? json) {
    if (json is! Map) return null;
    final name = json['version_name'];
    final code = json['version_code'];
    final size = json['size'];
    final sha = json['sha256'];
    final notes = json['notes'];
    if (name is! String || !_versionName.hasMatch(name.trim())) return null;
    if (code is! int || code <= 0) return null;
    if (size is! int || size <= 0 || size > maxApkBytes) return null;
    if (sha is! String || !_sha256Hex.hasMatch(sha.trim())) return null;
    if (notes != null && notes is! String) return null;
    var n = (notes as String? ?? '').trim();
    if (n.length > maxNotesChars) n = '${n.substring(0, maxNotesChars).trimRight()}…';
    return UpdateInfo(versionName: name.trim(), versionCode: code, size: size, sha256: sha.trim().toLowerCase(), notes: n);
  }

  /// True when this is a newer build than the installed one (Android installs only a higher version code over an app).
  bool isNewerThan(int installedVersionCode) => versionCode > installedVersionCode;

  /// The same published file (a re-published update with the same number but other bytes is a different one).
  bool sameFileAs(UpdateInfo o) => versionCode == o.versionCode && size == o.size && sha256 == o.sha256;

  /// "66 MB", for the banner.
  String get sizeText => megabytes(size);

  @override
  String toString() => 'UpdateInfo($versionName, $versionCode, $size bytes)';
}

/// True when [info] is an update for an app whose version code is [installed].
bool isUpdate(UpdateInfo? info, int installed) => info != null && info.isNewerThan(installed);

/// Bytes in whole megabytes ("0.4 MB" below 1), as the banner shows them.
String megabytes(int bytes) {
  final mb = bytes / (1024 * 1024);
  return mb < 1 ? '${mb.toStringAsFixed(1)} MB' : '${mb.round()} MB';
}
