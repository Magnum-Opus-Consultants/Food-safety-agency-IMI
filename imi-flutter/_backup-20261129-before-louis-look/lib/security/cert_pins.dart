// Certificate pinning for the IMI server (https://imi.fsa-pty.co.za), by PUBLIC KEY (SHA-256 of the SubjectPublicKeyInfo, base64), not
// by the leaf certificate: Let's Encrypt renews the leaf every 90 days (often with a new key), so only CA keys are pinned.
//
// WHY THIS IS DONE IN DART, AND HOW: Dart's HttpClient does its own TLS (BoringSSL) and does NOT read Android's
// network_security_config, so a <pin-set> there would not protect this app at all. Dart also exposes only the LEAF certificate of a
// connection (no access to the presented chain), so "find a pinned key in the chain" cannot be checked after the handshake. Instead the
// client's SecurityContext trusts ONLY the pinned ISRG root keys (the device's and the user's CA stores are NOT used). The normal chain
// check (signatures, dates, host name) therefore succeeds only when the server's chain leads to one of these pinned keys; anything else,
// e.g. a proxy on a compromised Wi-Fi with its own CA, or a certificate from any other public CA, fails the handshake. badCertificateCallback
// always answers false: a certificate that fails the check is never accepted.
//
// Every bundled trust anchor is itself checked against [imiRootPins] when the client is built ([pinnedSecurityContext]), and
// [chainMatchesPins] is unit-tested against the live chain. The Let's Encrypt intermediates are listed as pins too (documentation and the
// chain test), but they are NOT required at run time: requiring one would break the app when Let's Encrypt brings in a new
// intermediate, which happens without notice; every one of them chains to a pinned root.
//
// Live chain (checked 26 Nov 2026): imi.fsa-pty.co.za <- YE2 <- Root YE (cross-signed by X2) <- ISRG Root X2 (cross-signed by X1).
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;
import 'package:http/io_client.dart';

/// What the person sees when the server cannot be verified (the pins did not match, or the chain did not verify).
const String untrustedServerText = 'Cannot verify the server. Do not use this network.';

/// The pinned ISRG root keys: the only trust anchors of the app's HTTPS client.
const Map<String, String> imiRootPins = {
  'C5+lpZ7tcVwmwQIMcRtPbsQtWLABXhQzejna0wHFr8M=': 'ISRG Root X1 (RSA 4096, until 2035)',
  'diGVwiVYbubAI3RW4hB9xU8e/CH2GnkuvVFZE8zmgzI=': 'ISRG Root X2 (ECDSA P-384, until 2040)',
  'sCkq5UWXjg+7mKu9lMhhYF5bGLsy7VI/UNW3tccdR7w=': 'ISRG Root YE (ECDSA, Gen Y, until 2045; the live chain uses it)',
  'fk6IOKit1ild5647BH06ujSIq5XbCgqlbYl6ANhhi88=': 'ISRG Root YR (RSA, Gen Y, until 2045)',
};

/// The Let's Encrypt intermediates in use now (any one of them chains to a pinned root).
const Map<String, String> imiIntermediatePins = {
  's/tdAOmUzd8syaTuqfgGvFcn6DzA5Cmb+Vby1ST+U3Y=': "Let's Encrypt YE2 (issues the live certificate)",
  'brzvtCELCIZUo4sD/qPX0ccRtPsd3DY6RfmxpOU9oB4=': "Let's Encrypt YE1",
  'ppiiCCS+BOR6GjPE+kiHMb6SAR8jox6QDiyibJwqz84=': "Let's Encrypt YE3",
  'LoMHBotttiDko50Gi13uXW71eIy7LAttI+rYT8wXF4w=': "Let's Encrypt YR1",
  'nWN7PSep5XDQdge5zK24CnCRXHr3KvzhKEGxsdqCX9E=': "Let's Encrypt YR2",
  'UaqofZhLVZrGnpKfiIoCLYMuCJ/026CkErUQG8pLx5k=': "Let's Encrypt YR3",
  'y7xVm0TVJNahMr2sZydE2jQH8SquXV9yLF9seROHHHU=': "Let's Encrypt E7",
  'iFvwVyJSxnQdyaUvUERIf+8qk7gRze3612JMwoO3zdU=': "Let's Encrypt E8",
  'kZwN96eHtZftBWrOZUsd6cA4es80n3NzSk/XtYz2EqQ=': "Let's Encrypt R12",
  'AlSQhgtJirc8ahLyekmtX+Iw+v46yPYRLJt9Cq1GlB0=': "Let's Encrypt R13",
};

/// Every pinned key.
final Set<String> imiPins = {...imiRootPins.keys, ...imiIntermediatePins.keys};

// ---------------- SPKI extraction (minimal DER reader) ----------------

class _Tlv {
  final int tag;
  final int start; // first byte of the tag
  final int valueStart;
  final int end; // one past the last value byte
  const _Tlv(this.tag, this.start, this.valueStart, this.end);
}

_Tlv _readTlv(Uint8List b, int at) {
  if (at + 2 > b.length) throw const FormatException('truncated DER');
  final tag = b[at];
  var len = b[at + 1];
  var pos = at + 2;
  if (len & 0x80 != 0) {
    final n = len & 0x7f;
    if (n == 0 || n > 4 || pos + n > b.length) throw const FormatException('bad DER length');
    len = 0;
    for (var i = 0; i < n; i++) {
      len = (len << 8) | b[pos++];
    }
  }
  if (pos + len > b.length) throw const FormatException('truncated DER');
  return _Tlv(tag, at, pos, pos + len);
}

/// The DER bytes of the SubjectPublicKeyInfo of an X.509 certificate (DER).
Uint8List spkiOf(Uint8List certDer) {
  final cert = _readTlv(certDer, 0);
  if (cert.tag != 0x30) throw const FormatException('not a certificate');
  final tbs = _readTlv(certDer, cert.valueStart);
  if (tbs.tag != 0x30) throw const FormatException('not a certificate');
  var at = tbs.valueStart;
  if (_readTlv(certDer, at).tag == 0xa0) at = _readTlv(certDer, at).end; // [0] version
  // serial, signature algorithm, issuer, validity, subject, then subjectPublicKeyInfo
  for (var i = 0; i < 5; i++) {
    at = _readTlv(certDer, at).end;
  }
  final spki = _readTlv(certDer, at);
  if (spki.tag != 0x30 || spki.end > tbs.end) throw const FormatException('no public key info');
  return Uint8List.sublistView(certDer, spki.start, spki.end);
}

/// base64(SHA-256(SubjectPublicKeyInfo)) of a certificate (DER): the usual "pin-sha256" value.
String spkiSha256(Uint8List certDer) => base64.encode(sha256.convert(spkiOf(certDer)).bytes);

/// True when at least one certificate of [chainDer] has a pinned key. A certificate that cannot be read counts as no match.
bool chainMatchesPins(Iterable<Uint8List> chainDer, [Set<String>? pins]) {
  final want = pins ?? imiPins;
  for (final c in chainDer) {
    try {
      if (want.contains(spkiSha256(c))) return true;
    } on FormatException {
      continue;
    } on RangeError {
      continue;
    }
  }
  return false;
}

/// The DER certificates of a PEM text.
List<Uint8List> pemToDer(String pem) => [
      for (final m in RegExp(r'-----BEGIN CERTIFICATE-----([\s\S]*?)-----END CERTIFICATE-----').allMatches(pem))
        base64.decode(m.group(1)!.replaceAll(RegExp(r'\s'), '')),
    ];

// ---------------- the pinned client ----------------

/// A SecurityContext that trusts ONLY the pinned roots. Throws (fails closed) if a bundled anchor is not a pinned root key.
SecurityContext pinnedSecurityContext() {
  final anchors = pemToDer(imiTrustAnchorsPem);
  if (anchors.length != imiRootPins.length || !anchors.every((d) => imiRootPins.containsKey(spkiSha256(d)))) {
    throw StateError('The bundled trust anchors do not match the pinned keys.');
  }
  return SecurityContext(withTrustedRoots: false)..setTrustedCertificatesBytes(utf8.encode(imiTrustAnchorsPem));
}

/// The app's HTTPS client: only servers whose chain leads to a pinned key are talked to. A bad certificate is never accepted.
http.Client pinnedHttpClient({Duration connectionTimeout = const Duration(seconds: 30)}) {
  final io = HttpClient(context: pinnedSecurityContext())
    ..connectionTimeout = connectionTimeout
    ..badCertificateCallback = (X509Certificate cert, String host, int port) => false;
  return IOClient(io);
}

/// True when [e] is a failed certificate check (a pin mismatch, an unverifiable chain, a wrong host name), not a plain "no signal"
/// (a connection dropped during the handshake stays "no signal"). The http package may wrap the TLS error, so its text is checked.
bool isCertificateFailure(Object e) {
  final s = e.toString().toUpperCase();
  return s.contains('CERTIFICATE_VERIFY_FAILED') || (s.contains('HANDSHAKE') && s.contains('CERTIFICATE'));
}

/// The pinned roots (PEM, from https://letsencrypt.org/certificates/; SHA-256 fingerprints of X1 96:BC:EC:06..., X2 69:72:9B:8E...).
const String imiTrustAnchorsPem = '''
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIB2TCCAWCgAwIBAgIRAKQCa6LvbHwg1AR+XmWmk4AwCgYIKoZIzj0EAwMwLjEL
MAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWUUwHhcN
MjUwOTAzMDAwMDAwWhcNNDUwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzENMAsG
A1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTB2MBAGByqGSM49AgEGBSuBBAAi
A2IABDwS/6vhrcVqcbBo+wgdI3fwn9x7DNJJOY/lTOti0vkwuRN87RhEhTH17E7X
yFjWsPYhIPt/wzOqxTd2b+4ZJNy9ID04YywF9U5zasDVyGSNErVNtz8uSGh5izW8
7j77GaNCMEAwDgYDVR0PAQH/BAQDAgEGMA8GA1UdEwEB/wQFMAMBAf8wHQYDVR0O
BBYEFKPIJlqOoUzQNWP8myPIOq5W809WMAoGCCqGSM49BAMDA2cAMGQCMHhMr8N9
LdL1VQKs9BdV81r76eXRB6mtjuNjzk6/lBsPNToWLTDzGYgtQKO1jl63uAIwGV7m
onyF377c+MM1oqVNs17sgu7F9YKZwgLmVbeOMDbKAXHtKMDLbiGllCcs8f47
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFKTCCAxGgAwIBAgIRAOxGNJNgz0sP+KmC2Tqpyj0wDQYJKoZIhvcNAQELBQAw
LjELMAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWVIw
HhcNMjUwOTAzMDAwMDAwWhcNNDUwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzEN
MAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZUjCCAiIwDQYJKoZIhvcNAQEB
BQADggIPADCCAgoCggIBANvGJnN78CTJdWL3+eGfsLN5TrNBJs+VH9hRXqRbwxu9
sGNiB0BD1fcOxbSUQCJIM1xE13Db+5Cw1w0s0EBYsvuIP/6joF0w8cuImbgR1OGg
YbSQ4OpzI+DG8SGuTlcE873OCS+kh3srlo6vl43M5OJg4Aeo1sfHp6kTJDoIiFBN
JAY+OKfX/FUvYKuhjT+no49lmqmupSBI5PkBQiqrEGtWU5uxU/cQWHGu8jSjFBzn
ZqvbNPLMXMLFxCb3WTfrJBXXjqvWG+v4bjzxjjeAtOlU7qarRDvNOyAuQYLln904
M+faKx8hnLCpJ15ZqaEgcNlY+9MMWcC5yvL2A2j3l9+2buggZX+dOE91zYmIdawT
vSZuVvlbRrAlLxIB6pwMBjneXCjYQ8+3BCCjssbSNpZU3hTcBDdhfAlEDlYr6pEa
tnMdmDT5BqnKC92bd0EhM1fbLHioLccLCuievT8ZkPhZrq7Mii7gNXAcUEAR8+lz
Yal+9zTg7C5DALyVOeG/CqfRAMn1KSHCR0NSA6P8tn/mGRlnCct5rtVCLnVySVpU
6H1qGg3DgTOuskf8eahTMiYbI5ezPJmO5ertalskQ1utp74+eDy92PI4ftHKTbq9
IWhH4YZKh3WnJEIt+oQvlYZbY8tpEroKrFB6PFGzrJIDRyts4HqvuH52RFj2zv/B
AgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNVHRMBAf8EBTADAQH/MB0GA1Ud
DgQWBBTe51tg0CJtQCh9Pw0B/qS1UrRRlDANBgkqhkiG9w0BAQsFAAOCAgEAWHnf
713Bdkq7t5yN2dNIgQakUb94X9WuyhMEHHkgx4oDpSUlnG0w4g94MoqaEUE31ZjR
LU7L5LD1g9ujFHTQu8AD215AHMVQFbm6j8hQxdXHAzDajFNQnOlDJrLjzIx176oy
AjvUtejZx2NNmdb5fd0WGVGsCdoAJ3N8ozo7ajE8t6vfxStZb4BQ9WYJGHUDrv2N
i5tJF6CNiPnlzs3BUfECRbE4JSk+jvy8+VoGiFE8qsH/j78x2fjgQhAQFV7P7Zxy
dBTZ1wEkNpZNW2qnaK1SKBLa+xf6E06YRIq5uaI+HWH8SY1y5VbRgzq40EKg3yxP
06fz+uYAUIFJoLNfhwRCc3Q6pQVuMX3yAjHAes4gk4moGcLQ5p7HAh39yeylZc1J
41sx/jKwLIkPE6Rr1Nf4pxdsxf9SA4yOEiAkDgq04DVxn8hgYFdUtBCuiuVC2heA
EiqVEa+8QZjuw8Gj0EbHXcRd1nInvGqRS1o9Is7YBdQN57X1AYveGBNNqjICSb7c
awuw1EawTDrs13VUlJVEsbQ0/O/1aaV73mCdOQ8azqL2KTv1Ewu1xbquE2S+kdQU
To9TUwat3wUA6cwXh1EfpS/3fJ0aGah5hdpRyoCLDlsSn8tkrjMfFFX0viC+GxHc
sI1ANRYvqSFC2X1VRZfDg+wD6E21BccmifG4yWc=
-----END CERTIFICATE-----
''';
