// app-latest.json: parsing (good, bad, missing fields), the version comparison, and the version bookkeeping (pubspec = config).
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/config.dart';
import 'package:imi_inspector/update/update_info.dart';

const sha = 'ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12';

Map<String, dynamic> good() =>
    {'version_name': '0.2.1', 'version_code': 3, 'size': 68886159, 'sha256': sha, 'notes': "What's new, one or two short lines"};

void main() {
  group('parse', () {
    test('a complete answer', () {
      final u = UpdateInfo.parse(good())!;
      expect(u.versionName, '0.2.1');
      expect(u.versionCode, 3);
      expect(u.size, 68886159);
      expect(u.sha256, sha);
      expect(u.notes, "What's new, one or two short lines");
      expect(u.sizeText, '66 MB');
    });

    test('notes may be left out or null; extra fields are ignored; the hash is kept in lower case; spaces trimmed', () {
      expect(UpdateInfo.parse({...good()}..remove('notes'))!.notes, '');
      expect(UpdateInfo.parse({...good(), 'notes': null})!.notes, '');
      expect(UpdateInfo.parse({...good(), 'notes': '  Test update \n'})!.notes, 'Test update');
      expect(UpdateInfo.parse({...good(), 'released': '2026-11-28', 'min_sdk': 24}), isNotNull);
      expect(UpdateInfo.parse({...good(), 'sha256': sha.toUpperCase()})!.sha256, sha);
      expect(UpdateInfo.parse({...good(), 'version_name': ' 0.2.1 '})!.versionName, '0.2.1');
    });

    test('very long notes are cut, the banner stays a banner', () {
      final u = UpdateInfo.parse({...good(), 'notes': 'x' * 2000})!;
      expect(u.notes.length, lessThanOrEqualTo(maxNotesChars + 1));
      expect(u.notes, endsWith('…'));
    });

    test('anything but a JSON object is no update info', () {
      for (final j in [null, 'text', 3, <dynamic>[], [good()]]) {
        expect(UpdateInfo.parse(j), isNull, reason: '$j');
      }
    });

    test('every required field missing in turn is no update info', () {
      for (final k in ['version_name', 'version_code', 'size', 'sha256']) {
        expect(UpdateInfo.parse({...good()}..remove(k)), isNull, reason: 'without $k');
        expect(UpdateInfo.parse({...good(), k: null}), isNull, reason: '$k null');
      }
    });

    test('a field of the wrong type or out of range is no update info', () {
      final bad = <String, List<Object?>>{
        'version_code': ['3', 3.0, 0, -1, true],
        'size': ['68886159', 1.5, 0, -5, maxApkBytes + 1],
        'sha256': [sha.substring(1), '${sha}0', 'zz${sha.substring(2)}', '', 123],
        'version_name': ['', ' ', '0.2.1 <b>', 'a' * 40, 2, '.1'],
        'notes': [5, <String>['x'], <String, String>{}],
      };
      bad.forEach((k, values) {
        for (final v in values) {
          expect(UpdateInfo.parse({...good(), k: v}), isNull, reason: '$k = $v');
        }
      });
    });
  });

  group('version comparison', () {
    test('only a higher version code is an update', () {
      final u = UpdateInfo.parse(good())!; // version code 3
      expect(u.isNewerThan(2), isTrue);
      expect(u.isNewerThan(3), isFalse, reason: 'the same build');
      expect(u.isNewerThan(4), isFalse, reason: 'older than the installed one');
      expect(isUpdate(u, 2), isTrue);
      expect(isUpdate(u, 3), isFalse);
      expect(isUpdate(null, 2), isFalse);
    });

    test('the version code decides, not the name', () {
      final u = UpdateInfo.parse({...good(), 'version_name': '0.1.9', 'version_code': ImiConfig.appBuild + 1})!;
      expect(u.isNewerThan(ImiConfig.appBuild), isTrue);
    });

    test('the same published file', () {
      final a = UpdateInfo.parse(good())!;
      expect(a.sameFileAs(UpdateInfo.parse({...good(), 'notes': 'other words'})!), isTrue);
      expect(a.sameFileAs(UpdateInfo.parse({...good(), 'size': 1})!), isFalse);
      expect(a.sameFileAs(UpdateInfo.parse({...good(), 'sha256': 'f' * 64})!), isFalse);
    });

    test('megabytes', () {
      expect(megabytes(68886159), '66 MB');
      expect(megabytes(400 * 1024), '0.4 MB');
    });
  });

  test('version bookkeeping: this build is 0.2.3 (5), and pubspec.yaml says the same as lib/core/config.dart', () {
    expect(ImiConfig.appVersion, '0.2.3');
    expect(ImiConfig.appBuild, 5);
    final line = File('pubspec.yaml').readAsLinesSync().firstWhere((l) => l.startsWith('version:'));
    expect(line.trim(), 'version: ${ImiConfig.appVersion}+${ImiConfig.appBuild}');
  });
}
