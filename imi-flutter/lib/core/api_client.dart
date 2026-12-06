// The Django API as the web phone page uses it (frontend/app/phone/page.js `call`), for a native client.
//
// Headers on EVERY request: `X-IMI-Phone-Page: 2` (people/auth.py PHONE_PAGE_MARK: without it the phone sign-in is refused 426 and
// every call with a phone pass 401 `client_too_old`), `Content-Type: application/json`.
// Authorization: `Bearer <phone pass>` once there is a pass (Django checks it); before it (the sign-in) none: the site password (HTTP
// Basic) that once stood in front was retired on 27 Nov 2026 (ImiConfig.gateUser is empty, so no Basic header is sent). No cookies and no CSRF token: the phone pass is checked by
// BearerTokenAuthentication before DRF's session auth (the only place CSRF is enforced) runs, and the phone sign-in sets no cookie.
// No cookie jar is kept, so a stray session cookie can never make session auth (and its CSRF check) apply.
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../security/cert_pins.dart';
import 'config.dart';
import 'services.dart';

const String phonePageMark = '2';

/// The status of a call whose server could not be verified (certificate pinning, lib/security/cert_pins.dart). Not 0, so the sync shows
/// the warning instead of "no signal"; not 401/403/422, so nothing is dropped or set aside: the outbox is kept and tried again later.
const int untrustedServerStatus = 495;

class ApiResponse {
  final int status; // 0 = no answer (no signal, timeout, the server did not answer); 495 = the server could not be verified
  final dynamic body; // decoded JSON (Map/List) or null
  const ApiResponse(this.status, this.body);
  bool get ok => status == 200;
  Map<String, dynamic> get map => body is Map ? (body as Map).cast<String, dynamic>() : <String, dynamic>{};
  String? get code => map['code']?.toString() ?? map['reason_code']?.toString();
  String? get detail => map['detail'] is String ? map['detail'] as String : null;
}

class ApiClient {
  final http.Client _http;
  final String baseUrl;
  final String? gateUser;
  final String? gatePass;
  final Duration timeout;

  ApiClient({http.Client? client, String? baseUrl, String? gateUser, String? gatePass, this.timeout = const Duration(seconds: 30)})
      : _http = client ?? pinnedHttpClient(), // pinned to the IMI server's CA keys: a stranger's certificate is refused
        baseUrl = baseUrl ?? ImiConfig.baseUrl,
        gateUser = gateUser ?? ImiConfig.gateUser,
        gatePass = gatePass ?? ImiConfig.gatePass;

  Map<String, String> headers({String? token}) {
    final h = <String, String>{'Content-Type': 'application/json', 'Accept': 'application/json', 'X-IMI-Phone-Page': phonePageMark};
    if (token != null && token.isNotEmpty) {
      h['Authorization'] = 'Bearer $token';
    } else if (gateUser != null && gateUser!.isNotEmpty) {
      h['Authorization'] = 'Basic ${base64.encode(utf8.encode('$gateUser:${gatePass ?? ''}'))}';
    }
    return h;
  }

  /// One call to /api/v1/`path`. Never throws: no answer is status 0.
  Future<ApiResponse> call(String path, {String method = 'GET', Object? body, String? token, Map<String, String>? query}) async {
    var uri = Uri.parse('$baseUrl/api/v1/$path');
    if (query != null && query.isNotEmpty) uri = uri.replace(queryParameters: query);
    try {
      final req = http.Request(method, uri)..headers.addAll(headers(token: token));
      if (body != null) req.body = jsonEncode(body);
      final streamed = await _http.send(req).timeout(timeout);
      final res = await http.Response.fromStream(streamed).timeout(timeout);
      dynamic data;
      try {
        data = res.body.isEmpty ? null : jsonDecode(utf8.decode(res.bodyBytes));
      } catch (_) {
        data = null; // nginx's HTML pages
      }
      return ApiResponse(res.statusCode, data);
    } catch (e) {
      if (isCertificateFailure(e)) {
        return const ApiResponse(untrustedServerStatus, {'code': 'untrusted_server', 'detail': untrustedServerText}); // fail closed
      }
      return const ApiResponse(0, null);
    }
  }

  // ---- the routes the phone uses ----
  Future<ApiResponse> login(String login, String password, {String deviceLabel = 'flutter app'}) => call('auth/login',
      method: 'POST', body: {'login_name': login, 'password': password, 'client': 'phone', 'device_label': deviceLabel});
  Future<ApiResponse> me(String token) => call('auth/me', token: token);
  Future<ApiResponse> logout(String token) => call('auth/logout', method: 'POST', body: const {}, token: token);
  Future<ApiResponse> setup(String token) => call('setup', token: token);
  Future<ApiResponse> formCurrent(String token, [String code = 'RM-MORNING']) => call('forms/$code/current', token: token);
  Future<ApiResponse> formVersion(String token, int versionNo, [String code = 'RM-MORNING']) =>
      call('forms/$code/versions/$versionNo', token: token);
  Future<ApiResponse> fsaPeople(String token) => call('phone/fsa-people', token: token);
  /// The production definition (Production build spec, 29 Nov 2026): GET /api/v1/production/definition?species_group=...
  Future<ApiResponse> productionDefinition(String token, String speciesGroup) =>
      call('production/definition', token: token, query: {'species_group': speciesGroup});
  Future<ApiResponse> openDays(String token) => call('open-days', token: token);
  Future<ApiResponse> recordState(String token, String recordId) => call('records/$recordId/state', token: token);
  Future<ApiResponse> notifications(String token) => call('me/notifications', token: token);
  Future<ApiResponse> sync(String token, Map<String, dynamic> body) => call('sync', method: 'POST', body: body, token: token);

  // ---- the app update (lib/update/): two files outside /api/v1/, behind nginx's check of the phone pass ----
  // The same pinned client and the same headers as every call (Bearer pass + X-IMI-Phone-Page), never the site password. Redirects are
  // NOT followed: nginx answers a pass it does not accept with 302 or 401, and either is "no update", never a page to download.
  static const String appLatestPath = '/download/app-latest.json';
  static const String appUpdatePath = '/download/app-update.apk';

  /// GET /download/app-latest.json. Never throws: no answer is status 0, an unverifiable server 495, a body that is not JSON null.
  Future<ApiResponse> appLatest(String token) async {
    if (token.isEmpty) return const ApiResponse(0, null);
    try {
      final req = http.Request('GET', Uri.parse('$baseUrl$appLatestPath'))
        ..followRedirects = false
        ..headers.addAll(headers(token: token));
      final streamed = await _http.send(req).timeout(timeout);
      final res = await http.Response.fromStream(streamed).timeout(timeout);
      dynamic data;
      try {
        // A file written by hand on the server may start with a byte order mark: not part of the JSON.
        final text = utf8.decode(res.bodyBytes);
        data = text.trim().isEmpty ? null : jsonDecode(text.startsWith('﻿') ? text.substring(1) : text);
      } catch (_) {
        data = null;
      }
      return ApiResponse(res.statusCode, data);
    } catch (e) {
      if (isCertificateFailure(e)) return const ApiResponse(untrustedServerStatus, {'code': 'untrusted_server', 'detail': untrustedServerText});
      return const ApiResponse(0, null);
    }
  }

  /// Opens GET /download/app-update.apk; the caller reads (or cancels) the body stream. Throws as http does when there is no answer.
  /// [abortTrigger]: completing it stops the download (the connection is closed).
  Future<http.StreamedResponse> appUpdateApk(String token, {Future<void>? abortTrigger}) {
    if (token.isEmpty) throw ArgumentError('no phone pass');
    final req = http.AbortableRequest('GET', Uri.parse('$baseUrl$appUpdatePath'), abortTrigger: abortTrigger)
      ..followRedirects = false
      ..headers.addAll(headers(token: token))
      ..headers.remove('Content-Type')
      ..headers['Accept'] = 'application/vnd.android.package-archive';
    return _http.send(req).timeout(timeout);
  }

  void close() => _http.close();
}

/// The sign-in refusal as the web phone shows it (page.js SignIn: `body.detail` or "Refused (status)"; status 0 = no signal).
ImiException signInRefusal(ApiResponse r) {
  if (r.status == untrustedServerStatus) return ImiException('untrusted_server', untrustedServerText);
  if (r.status == 0) return ImiException('network', 'No signal. Signing in needs signal once.');
  if (r.code == 'client_too_old') return ImiException('client_too_old', 'This app is out of date: update it, then sign in again.');
  final code = switch (r.status) { 401 => 'auth', 403 => 'not_permitted', 429 => 'too_many_tries', 503 => 'signin_closed', _ => 'refused' };
  return ImiException(code, r.detail ?? 'Refused (${r.status}).');
}

/// Any other call's refusal in plain words. 401/403 with a pass = sign in again (the pass was dropped or the phone was cut off).
ImiException callRefusal(ApiResponse r) {
  if (r.status == untrustedServerStatus) return ImiException('untrusted_server', untrustedServerText);
  if (r.status == 0) return ImiException('network', 'No signal. It is tried again when there is signal.');
  if (r.code == 'client_too_old') return ImiException('client_too_old', 'This app is out of date: update it, then sign in again.');
  if (r.status == 401 || r.status == 403) return ImiException('auth', 'Sign in again (with signal). Nothing on this phone is lost.');
  if (r.status == 503) return ImiException('server_busy', r.detail ?? 'The server cannot answer now. Nothing is lost: it is tried again.');
  return ImiException('refused', r.detail ?? 'Refused (${r.status}).');
}
