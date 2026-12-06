// Certificate pinning (lib/security/cert_pins.dart): the SPKI pin check against the REAL chain served by https://imi.fsa-pty.co.za
// (captured 26 Nov 2026 with `openssl s_client -showcerts`), and the pinned client's trust anchors.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/security/cert_pins.dart';

// 0: imi.fsa-pty.co.za (leaf, ECDSA P-256), 1: Let's Encrypt YE2, 2: Root YE cross-signed by ISRG Root X2, 3: ISRG Root X2 cross-signed by X1.
const List<String> liveChainB64 = [
  'MIIDhzCCAw2gAwIBAgISBYdbYaq2GR03Kka7+vWxOvgbMAoGCCqGSM49BAMDMDMxCzAJBgNVBAYTAlVTMRYwFAYDVQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTIwHhcNMjYxMTI2MDc1MjQ0WhcNMjcwMjI0MDc1MjQzWjAcMRowGAYDVQQDExFpbWkuZnNhLXB0eS5jby56YTBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABLWUY6uAALBsJP+5uPXqleIgXLZBHdSh+NjqFeXqnbis53q0vKYAmcR3c+vX+xTm3+lxVDp+MQxPHSB1matqmhGjggIWMIICEjAOBgNVHQ8BAf8EBAMCB4AwEwYDVR0lBAwwCgYIKwYBBQUHAwEwDAYDVR0TAQH/BAIwADAdBgNVHQ4EFgQUsh9EPKblF+C8qcfPbpbFTVQ0r+IwHwYDVR0jBBgwFoAUuVnyjs8i8IbTN0j/dhQYuoLYVYcwMwYIKwYBBQUHAQEEJzAlMCMGCCsGAQUFBzAChhdodHRwOi8veWUyLmkubGVuY3Iub3JnLzAcBgNVHREEFTATghFpbWkuZnNhLXB0eS5jby56YTATBgNVHSAEDDAKMAgGBmeBDAECATAuBgNVHR8EJzAlMCOgIaAfhh1odHRwOi8veWUyLmMubGVuY3Iub3JnLzI4LmNybDCCAQMGCisGAQQB1nkCBAIEgfQEgfEA7wB2AEaiOWfGDbZGh8ZvPfmZlHaTpqYRIIRX1VXn49Ch2bZGAAABohcNQ18AAAQDAEcwRQIhAKJgnTscgeOA6vgQJW9MKeGJmPv0hzFgIaKPErUGH5awAiAvnoP3ORx0Cg/jagYZoj97SAj4ex5BUo2o0AlSmBvhoAB1AByfaCzp+vBFaVD4G5aKh93bMhDYTObIsuOCUkrEz1mfAAABohcNQ3UAAAQDAEYwRAIgVgUTmwyeIWnxYGBLaMQ9jqrhf5Qf8CNlXuYkZeFSqUMCIHQyzqywjAVxinETUI1o2Qn1xt202o/0/ME8mZK/20LIMAoGCCqGSM49BAMDA2gAMGUCMCrM03H0Uexi7n3HQfIXtWNTGISWHC5cPyjNwFkgoHJ5uH7O2URf8IHI7uu214oanAIxANkncn6giRHGUDAkOAocSxnT4ABwbz3vKONKHozOZOo4j2FPr7J7LDxjiC1Rxu0sHQ==',
  'MIICjDCCAhGgAwIBAgIQTfOxXdbAeExQfNN7WObxFTAKBggqhkjOPQQDAzAuMQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0yNTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYDVQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTIwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAARxmrQzkdbEEL3MqXt3dJQttYc47axkdDTHud5TPqM2z5uSD5cmk0WrHlWXvnlvqBLqiB34kluxIbmMyAiq3/YD6e80/vV259K8XQIdjFXloYOa0mIU71f7HQ09PvYDlw+jge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUFBwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFLlZ8o7PIvCG0zdI/3YUGLqC2FWHMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUFBwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNVHSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5sZW5jci5vcmcvMAoGCCqGSM49BAMDA2kAMGYCMQDIcnw5dcZLN9ffynXnnkLD/itSJEycJPb3sRkzeqBowup7vOsAwaqoCnNn/jh9wycCMQCJM6CPlaOC4pQYYbJtVPYbDKrIb2EKk5NpOpE6/XttQYZV/3gilB9l+Cc/DOVwmyg=',
  'MIICpjCCAiugAwIBAgIRAIchZfw0tuX7qK3Vs3BftTowCgYIKoZIzj0EAwMwTzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2VhcmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDIwHhcNMjYwNTEzMDAwMDAwWhcNMzIwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTB2MBAGByqGSM49AgEGBSuBBAAiA2IABDwS/6vhrcVqcbBo+wgdI3fwn9x7DNJJOY/lTOti0vkwuRN87RhEhTH17E7XyFjWsPYhIPt/wzOqxTd2b+4ZJNy9ID04YywF9U5zasDVyGSNErVNtz8uSGh5izW87j77GaOB6zCB6DAOBgNVHQ8BAf8EBAMCAQYwEwYDVR0lBAwwCgYIKwYBBQUHAwEwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4EFgQUo8gmWo6hTNA1Y/ybI8g6rlbzT1YwHwYDVR0jBBgwFoAUfEKWrt5LSDv6kviejM9ti6lyN5UwMgYIKwYBBQUHAQEEJjAkMCIGCCsGAQUFBzAChhZodHRwOi8veDIuaS5sZW5jci5vcmcvMBMGA1UdIAQMMAowCAYGZ4EMAQIBMCcGA1UdHwQgMB4wHKAaoBiGFmh0dHA6Ly94Mi5jLmxlbmNyLm9yZy8wCgYIKoZIzj0EAwMDaQAwZgIxAMU19WCtmxVND8UHBZRoma49Z7jPs64Dma0eTu1OChVbB/2J7GV3nvYKAx54uk1G9QIxAO0miLVJu8PLNiXXXkiE/gsK3CTRTF/aeo4bMX42Zw40csRU6AC26hSW1/IWaas6dg==',
  'MIIEcDCCAligAwIBAgIQbI8dxyfHEX97r4U6yYD5zTANBgkqhkiG9w0BAQsFADBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMTAeFw0yNjA1MTMwMDAwMDBaFw0zMjA5MDIyMzU5NTlaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBTZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYwEAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9ItgKbppbd9/w+kHsOdx1ymgHDB/qo4H1MIHyMA4GA1UdDwEB/wQEAwIBBjAdBgNVHSUEFjAUBggrBgEFBQcDAQYIKwYBBQUHAwIwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwHwYDVR0jBBgwFoAUebRZ5nu25eQBc4AIiMgaWPbpm24wMgYIKwYBBQUHAQEEJjAkMCIGCCsGAQUFBzAChhZodHRwOi8veDEuaS5sZW5jci5vcmcvMBMGA1UdIAQMMAowCAYGZ4EMAQIBMCcGA1UdHwQgMB4wHKAaoBiGFmh0dHA6Ly94MS5jLmxlbmNyLm9yZy8wDQYJKoZIhvcNAQELBQADggIBAD2/e9frmMxNpCV03qUHegg+MV2wz9644YoXdqtH8RyWYcBO7xfjjGEXdU1e/o0OkEFiynUCOSIk/vLLo7ttz6CPAeNlWfC0XNkoGeWgK6jjXvozBaGuGH5n0UfoshMeWTuURqNN5G00sSXDTBrpp2+mgvdZQjb8K11TYMA25QA+YHNfbIEL0BniAhKS2gsnJjSzrdZLI+EZ7SEyqdR2rkjd1KutLDU+n3TFyxjniZVGur4YlhMP3mY/dV95IruAkkjOZier6hGBdEgZXXvaCz9u9iVEadsIE75pAGL8oHV5vxdARDiotRpul1IN/UZwzAbrfUFcw1HkAcYD/mlZfnQ2ieCF2MS7j3Vhv7JPDKp45fmykmzYNSrumRW0upFFKDBOoF7hsOb7oLyHS+Uft6jOUfOrogj8YUx38hKb2K20r42OgsSdDdxdeYWcMS3Sb6mwJeSZEYxJ2gaXnDSPaKhhrNkYwljyVQyr4Nq+MEJytXNTnHqaAcrNwZlVpcJL1KBnMrMjP7eanvUwL3FYj3cF17jtboLt7gLoi4+2rWZFvn+w54jmd/FIuhhZcEaU/wvU6BUNMtcVquVGHp7itQeDth5j+XL3j4WJ2SABwzUl6OeYdgpIt/ITZa+pTT0mQ/r5XyA4MEAiabn7XJjvCERlF2dcn2wqJw+CreTkkQ2R',
];

Uint8List der(int i) => base64.decode(liveChainB64[i]);

void main() {
  test('SPKI hashes of the live chain (same values as openssl pkey | sha256 | base64)', () {
    expect(spkiSha256(der(0)), 'AVg14kniNlD5m+qOJkyKHNOHH2oTdM9djD0U80UAK8M=');
    expect(spkiSha256(der(1)), 's/tdAOmUzd8syaTuqfgGvFcn6DzA5Cmb+Vby1ST+U3Y='); // YE2
    expect(spkiSha256(der(2)), 'sCkq5UWXjg+7mKu9lMhhYF5bGLsy7VI/UNW3tccdR7w='); // Root YE
    expect(spkiSha256(der(3)), 'diGVwiVYbubAI3RW4hB9xU8e/CH2GnkuvVFZE8zmgzI='); // ISRG Root X2
  });

  test('the live chain matches the pins; the leaf alone does not (its key changes on renewal, it is not pinned)', () {
    expect(chainMatchesPins([for (var i = 0; i < 4; i++) der(i)]), isTrue);
    expect(chainMatchesPins([der(0), der(1)]), isTrue); // leaf + intermediate only
    expect(chainMatchesPins([der(0)]), isFalse);
    expect(imiPins.contains(spkiSha256(der(0))), isFalse);
  });

  test('a chain with none of the pinned keys fails closed', () {
    expect(chainMatchesPins([der(0)], {'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='}), isFalse);
    expect(chainMatchesPins([for (var i = 0; i < 4; i++) der(i)], {'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='}), isFalse);
    expect(chainMatchesPins(const []), isFalse);
  });

  test('garbage or truncated certificates never match (and never throw)', () {
    expect(chainMatchesPins([Uint8List.fromList([1, 2, 3])]), isFalse);
    expect(chainMatchesPins([Uint8List.sublistView(der(1), 0, 200)]), isFalse);
    expect(chainMatchesPins([Uint8List(0)]), isFalse);
  });

  test('the bundled trust anchors are exactly the pinned ISRG roots X1, X2, YE, YR', () {
    final anchors = pemToDer(imiTrustAnchorsPem);
    expect(anchors.length, 4);
    expect({for (final a in anchors) spkiSha256(a)}, imiRootPins.keys.toSet());
    expect(pinnedSecurityContext(), isA<SecurityContext>());
  });

  test('a certificate failure is told apart from no signal', () {
    expect(isCertificateFailure(const HandshakeException('Handshake error in client',
        OSError('CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate(handshake.cc:297))'))), isTrue);
    expect(isCertificateFailure(Exception('ClientException with HandshakeException: CERTIFICATE_VERIFY_FAILED: Hostname mismatch')), isTrue);
    expect(isCertificateFailure(const HandshakeException('Connection terminated during handshake')), isFalse);
    expect(isCertificateFailure(const SocketException('Failed host lookup')), isFalse);
  });

  test('the refusal shown for an unverifiable server', () {
    const r = ApiResponse(untrustedServerStatus, {'code': 'untrusted_server', 'detail': untrustedServerText});
    expect(signInRefusal(r).message, 'Cannot verify the server. Do not use this network.');
    expect(callRefusal(r).message, 'Cannot verify the server. Do not use this network.');
  });

  test('live (LIVE=1): the pinned client reaches the real server', () async {
    final api = ApiClient();
    final r = await api.call('auth/me', token: 'not-a-real-pass');
    api.close();
    expect(r.status, isNot(untrustedServerStatus));
    expect(r.status, isNot(0));
  }, skip: Platform.environment['LIVE'] == '1' ? false : 'set LIVE=1 to run against the test site');

  test('a server whose chain does not lead to a pinned root is refused with the plain error (local TLS server, self-signed)', () async {
    // A local HTTPS server with a certificate the pinned client must refuse (stands in for a proxy on a compromised Wi-Fi).
    final ctx = SecurityContext()
      ..useCertificateChainBytes(utf8.encode(_selfSignedPem))
      ..usePrivateKeyBytes(utf8.encode(_selfSignedKey));
    final server = await HttpServer.bindSecure(InternetAddress.loopbackIPv4, 0, ctx);
    server.listen((req) => req.response
      ..statusCode = 200
      ..write('{}')
      ..close());
    try {
      final api = ApiClient(baseUrl: 'https://localhost:${server.port}', timeout: const Duration(seconds: 10));
      final r = await api.call('auth/me', token: 't');
      expect(r.status, untrustedServerStatus);
      expect(r.detail, untrustedServerText);
      api.close();
    } finally {
      await server.close(force: true);
    }
  });
}

// Test-only self-signed certificate and key for localhost (made for this test; trusted by nothing).
const String _selfSignedPem = '''
-----BEGIN CERTIFICATE-----
MIIBlDCCATugAwIBAgIUGEFZl7D5GYZO6Y19DO18Sa7DbzAwCgYIKoZIzj0EAwIw
FDESMBAGA1UEAwwJbG9jYWxob3N0MCAXDTI2MTEyNjEwNDQyOFoYDzIxMjYxMTAy
MTA0NDI4WjAUMRIwEAYDVQQDDAlsb2NhbGhvc3QwWTATBgcqhkjOPQIBBggqhkjO
PQMBBwNCAATndgnZ7xh1nHTjJfZwKVvbdN6F/2zQVO+dvD2tur1dfa7NQ9VE0SW/
wKANkyq/GNwQOIeX4GX3CTCXqK3t0Y+2o2kwZzAdBgNVHQ4EFgQU6EMt24illCoK
TqqbqHUzE3Cq4I8wHwYDVR0jBBgwFoAU6EMt24illCoKTqqbqHUzE3Cq4I8wDwYD
VR0TAQH/BAUwAwEB/zAUBgNVHREEDTALgglsb2NhbGhvc3QwCgYIKoZIzj0EAwID
RwAwRAIgaSMN0ElOTWyaudvmzSrBshW7102+ruSRQQJLU4XOruwCIFAtXlheaDdP
C/g7D62FEuNlJzv84DS3pey+Y0Ud8X9s
-----END CERTIFICATE-----
''';

const String _selfSignedKey = '''
-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgR+E917tQ3swlzi2K
nFGuj7g7ivENCZR4JpDhQgrbTnyhRANCAATndgnZ7xh1nHTjJfZwKVvbdN6F/2zQ
VO+dvD2tur1dfa7NQ9VE0SW/wKANkyq/GNwQOIeX4GX3CTCXqK3t0Y+2
-----END PRIVATE KEY-----
''';
