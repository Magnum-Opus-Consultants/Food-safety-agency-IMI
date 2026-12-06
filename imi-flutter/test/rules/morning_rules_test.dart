// The PHONE's Morning rules in Dart (lib/rules/morning_rules.dart) against the SAME vectors as the server and the web phone
// (test/rules/vectors/rules-vectors.json = imi-platform-work/shared/rules-vectors.json, unchanged), a twin of
// tests-repo/rules-js.test.js, including both agreement blocks (the server's fingerprints, byte for byte).

import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/rules/morning_rules.dart' as r;
import 'package:imi_inspector/rules/js_compat.dart';

const _dir = 'test/rules/vectors';
dynamic _load(String f) => jsonDecode(File('$_dir/$f').readAsStringSync());
dynamic _clone(dynamic o) => jsonDecode(jsonEncode(o));

void main() {
  final v = _load('rules-vectors.json') as Map<String, dynamic>;
  final form1 = _load('RM-MORNING-v1.json') as Map<String, dynamic>;
  final form2 = _load('RM-MORNING-v2.json') as Map<String, dynamic>;
  final v2 = v['v2'] as Map<String, dynamic>;
  var checked = 0;

  Map<String, dynamic> apply(Map values, Map? patch) {
    final out = Map<String, dynamic>.from(_clone(values) as Map);
    (patch ?? {}).forEach((k, x) {
      if (x == null) {
        out.remove(k);
      } else {
        out[k as String] = _clone(x);
      }
    });
    return out;
  }

  Map<String, dynamic> dayValues(Map c, Map base) =>
      apply(c.containsKey('replace_values') ? c['replace_values'] as Map : base['values'] as Map, c['patch'] as Map?);
  Map<String, dynamic> v2Form(Object? s) {
    final f = Map<String, dynamic>.from(_clone(form2) as Map);
    if (s != null) f['settings'] = s;
    return f;
  }

  void checkDay(Map c, Map<String, dynamic> form, Object? chillers, Map<String, dynamic> values, List<String> keys) {
    final ev = r.evaluate(form, chillers, values);
    final j = ev.toJson();
    final e = c['expect'] as Map;
    final name = c['name'];
    for (final k in keys) {
      if (e.containsKey(k)) expect(j[k], equals(e[k]), reason: '$name: $k');
    }
    for (final w in (e['missing_includes'] as List? ?? [])) {
      expect(ev.missing, contains(w), reason: '$name: missing $w');
    }
    for (final d in (e['decide'] as List? ?? [])) {
      expect(r.decideCheck(d[0] as String, d[1] as String?, ev), d[2], reason: '$name: ${d[0]}');
    }
    checked++;
  }

  group('shared vectors (rules-vectors.json)', () {
    test('R1 parse vectors', () {
      for (final p in v['parse'] as List) {
        final (val, err) = r.parseReading(p[0]);
        expect([val, err], equals([p[1], p[2]]), reason: jsonEncode(p[0]));
        checked++;
      }
    });

    test('R1 judge vectors (exactly on the limit is OK)', () {
      for (final b in v['judge'] as List) {
        for (final c in b['cases'] as List) {
          expect(r.judge(c[0], b['direction'], b['limit']), c[1], reason: '${c[0]} vs ${b['direction']} ${b['limit']}');
          checked++;
        }
      }
    });

    test('R6 lot vectors', () {
      for (final c in v['lots'] as List) {
        final g = r.lotEval(c['lot']);
        expect([g.ok, g.msg], equals([c['ok'], c['msg']]));
        checked++;
      }
    });

    test('R2 to R8 day vectors', () {
      for (final c in v['days'] as List) {
        checkDay(c as Map, form1, v['base_day']['chillers'], dayValues(c, v['base_day'] as Map),
            ['complete', 'fails', 'missing', 'am_missing', 'photo_wanted', 'am_problems']);
      }
    });

    test('R12 stale vectors', () {
      final base = dayValues({'patch': {}}, v['base_day'] as Map);
      for (final c in v['stale'] as List) {
        final decided = apply(base, c['decided_on'] as Map?);
        final h = r.morningFingerprint(form1, 2, decided);
        expect(r.morningFingerprint(form1, 2, apply(decided, c['now'] as Map?)) != h, c['stale'], reason: c['name']);
        if (c['back'] != null) {
          expect(r.morningFingerprint(form1, 2, apply(decided, c['back'] as Map?)) != h, c['stale_after_back'], reason: c['name']);
        }
        checked++;
      }
    });

    test('R13/R14 production probe vectors', () {
      for (final c in v['probe'] as List) {
        final g = r.productionProbe(c['latest'] as String?, c['stale']);
        expect(g.outcome, c['outcome']);
        if (c['outcome'] == 'rejected') {
          expect(g.reason, c['reason']);
        } else {
          expect(g.warnings, equals(c['warnings']));
        }
        checked++;
      }
    });

    test('agreement block v1: the phone fingerprint equals the server fingerprint for every day', () {
      final agreement = v['agreement'] as Map;
      expect(agreement.length, (v['days'] as List).length);
      for (final c in v['days'] as List) {
        expect(r.morningFingerprint(form1, v['base_day']['chillers'], dayValues(c as Map, v['base_day'] as Map)),
            agreement[c['name']], reason: c['name']);
        checked++;
      }
    });

    test('Codex r2 E: parse_stored vectors (pre-D7 cap of 4 decimals)', () {
      expect((v['parse_stored'] as List), isNotEmpty);
      for (final p in v['parse_stored'] as List) {
        final (val, err) = r.parseReading(p[0], r.storedMaxDecimals);
        expect([val, err], equals([p[1], p[2]]), reason: jsonEncode(p[0]));
        checked++;
      }
    });

    test('form v2: day vectors (R3, R4, R5, R8, R23)', () {
      expect(v2['days'] as List, isNotEmpty);
      for (final c in v2['days'] as List) {
        checkDay(c as Map, v2Form(c['settings']), v2['base_day']['chillers'], dayValues(c, v2['base_day'] as Map), [
          'complete', 'fails', 'missing', 'am_missing', 'photo_wanted', 'am_problems', 'hints', 'lot_findings', 'short_readings'
        ]);
      }
    });

    test('form v2: lot vectors', () {
      final li = (form2['items'] as List).firstWhere((i) => i['item_key'] == 'am.lot');
      for (final c in v2['lots'] as List) {
        final g = r.lotEval(c['lot'], li);
        expect([g.ok, g.msg], equals([c['ok'], c['msg']]), reason: c['name']);
        checked++;
      }
    });

    test('form v2: stale vectors (including the pinned site numbers)', () {
      final base = dayValues({'patch': {}}, v2['base_day'] as Map);
      for (final c in v2['stale'] as List) {
        final decided = apply(base, c['decided_on'] as Map?);
        final h = r.morningFingerprint(v2Form(c['settings_decided']), 2, decided);
        final now = apply(decided, c['now'] as Map?);
        final sNow = (c as Map).containsKey('settings_now') ? c['settings_now'] : c['settings_decided'];
        expect(r.morningFingerprint(v2Form(sNow), 2, now) != h, c['stale'], reason: c['name']);
        checked++;
      }
    });

    test('agreement block v2: the phone fingerprint equals the server fingerprint for every v2 day', () {
      final agreement = v2['agreement'] as Map;
      expect((agreement.keys.toList()..sort()), equals((v2['days'] as List).map((c) => c['name'] as String).toList()..sort()));
      for (final c in v2['days'] as List) {
        expect(r.morningFingerprint(v2Form(c['settings']), v2['base_day']['chillers'], dayValues(c as Map, v2['base_day'] as Map)),
            agreement[c['name']], reason: c['name']);
        checked++;
      }
    });

    tearDownAll(() {
      // ignore: avoid_print
      print('rules vectors checked: $checked');
    });
  });

  group('twins of the web tests', () {
    test('an ante-mortem answer becomes a failed item by form data only', () {
      final form = _clone(form1) as Map<String, dynamic>;
      for (final i in form['items'] as List) {
        if (i['item_key'] == 'am.dead') i['fail_value'] = 'yes';
      }
      final ev = r.evaluate(form, 2, dayValues({'patch': {'am.dead#1': {'answer': 'yes'}}}, v['base_day'] as Map));
      expect(ev.fails, ['Ante-mortem: Dead or dying in the pens? (Yes = problem): Yes']);
      expect(r.decideCheck('may', '', ev), 'reasons_required');
    });

    test('every ante-mortem problem answer is a finding, not a failed item, and MAY needs no reason', () {
      final ev = r.evaluate(form1, 2, dayValues({
        'patch': {
          'am.declaration#1': {'answer': 'no'},
          'am.dead#1': {'answer': 'yes'},
          'am.welfare#1': {'answer': 'yes'},
          'am.water#1': {'answer': 'no'},
        }
      }, v['base_day'] as Map));
      expect(ev.amProblems, ['am.declaration#1', 'am.dead#1', 'am.welfare#1', 'am.water#1']);
      expect(ev.fails, isEmpty);
      expect(ev.complete, isTrue);
      expect(r.decideCheck('may', '', ev), isNull);
      expect(r.decideCheck('not', 'a reason', ev), isNull);
    });

    test('Louis Q4: a failed Critical form item no longer blocks MAY', () {
      final form = _clone(form1) as Map<String, dynamic>;
      for (final i in form['items'] as List) {
        if (i['item_key'] == 'pre.soap') i['critical'] = true;
      }
      final ev = r.evaluate(form, 2, dayValues({'patch': {'pre.soap#1': {'answer': 'no'}}}, v['base_day'] as Map));
      expect(ev.fails, ['Soap at all hand-wash basins: No']);
      expect(ev.toJson().containsKey('critical_fails'), isFalse);
      expect(r.decideCheck('may', '', ev), 'reasons_required');
      expect(r.decideCheck('may', 'a reason', ev), isNull);
      expect(r.decideCheck('not', 'a reason', ev), isNull);
    });

    test('a NEW reading of 81.999 is refused where it is typed (2-decimal cap)', () {
      expect(r.parseReading('81.999').$2, 'too_many_decimals');
      expect(r.maxDecimals, 2);
    });

    test('a v1 day is judged by v1 (no hints, no lot findings)', () {
      final ev = r.evaluate(form1, 2, dayValues({'patch': {}}, v['base_day'] as Map));
      expect(ev.complete, isTrue);
      expect(ev.hints, isEmpty);
      expect(ev.lotFindings, isEmpty);
    });

    test('the rules module touches no storage, network or clock', () {
      for (final f in ['morning_rules.dart', 'js_compat.dart', 'day_form.dart']) {
        final src = File('lib/rules/$f').readAsStringSync();
        for (final bad in ['dart:io', 'package:http', 'DateTime', 'Random', 'shared_preferences', 'sqflite']) {
          expect(src.contains(bad), isFalse, reason: '$f must not use $bad');
        }
      }
    });
  });

  group('edge cases', () {
    test('parseReading: missing, blank, non-numeric and odd input', () {
      expect(r.parseReading(null), (null, 'empty'));
      expect(r.parseReading('   '), (null, 'empty'));
      expect(r.parseReading('abc'), (null, 'not_a_number'));
      expect(r.parseReading('1e3'), (null, 'not_a_number'));
      expect(r.parseReading('7.'), (null, 'not_a_number'));
      expect(r.parseReading('1,2,3'), (null, 'not_a_number'));
      expect(r.parseReading('1,5.0'), (null, 'not_a_number'));
      expect(r.parseReading('−7,5'), ('-7.5', null)); // minus sign and decimal comma
      expect(r.parseReading('–12'), ('-12', null)); // en dash
      expect(r.parseReading('-0.00'), ('0', null));
      expect(r.parseReading('007.50'), ('7.5', null));
      expect(r.parseReading(82), ('82', null)); // a number, not text
      expect(r.parseReading(7.5), ('7.5', null));
      expect(r.parseReading('1234567890123456'), (null, 'not_a_number')); // 16 integer digits
      expect(r.parseReading('123456789012345'), ('123456789012345', null));
      expect(r.parseReading('7.123', null), ('7.123', null));
      expect(r.parseReading('  7 ﻿'), ('7', null));
    });

    test('judge: exactly at the limits and around them', () {
      expect(r.judge('82', 'min', 82), 'ok');
      expect(r.judge('81.99', 'min', 82), 'out');
      expect(r.judge('82.0001', 'min', '82'), 'ok');
      expect(r.judge('40', 'min', 40), 'ok');
      expect(r.judge('39.99', 'min', 40), 'out');
      expect(r.judge('7', 'max', 7), 'ok');
      expect(r.judge('7.01', 'max', 7), 'out');
      expect(r.judge('-12', 'max', -12), 'ok');
      expect(r.judge('-11.99', 'max', -12), 'out');
      expect(r.judge('-0', 'max', '0'), 'ok');
      expect(() => r.judge('x', 'max', 7), throwsFormatException);
      expect(() => r.judge('7', 'up', 7), throwsArgumentError);
    });

    Map<String, dynamic> base() => dayValues({'patch': {}}, v['base_day'] as Map);

    test('sterilizer and hand-wash: 82 / 40 exactly pass, one below fails, fewer than 2 readings is missing', () {
      var vals = apply(base(), {
        'pre.ster#1': {'number': '1', 'value': '82'},
        'pre.ster#2': {'number': '2', 'value': '81,99'},
        'pre.hw#1': {'number': '1', 'value': '40'},
        'pre.hw#2': {'number': '2', 'value': '40.00'},
      });
      var ev = r.evaluate(form1, 2, vals);
      expect(ev.fails, ['Sterilizer 2: 81.99 °C is below 82 °C']);
      vals = apply(vals, {'pre.ster#2': null});
      ev = r.evaluate(form1, 2, vals);
      expect(ev.missing, ['Sterilizer: at least 2 readings (1 so far)']);
      expect(r.decideCheck('may', 'x', ev), 'decision_incomplete');
      expect(r.decideCheck('not', 'x', ev), isNull);
    });

    test('a non-numeric reading is missing, never a pass', () {
      final ev = r.evaluate(form1, 2, apply(base(), {'pre.hw#2': {'number': '2', 'value': 'warm'}}));
      expect(ev.missing, contains('Hand-wash basin reading incomplete'));
      expect(ev.complete, isFalse);
    });

    test('chiller limits: fresh 7 exactly OK, frozen -12 exactly OK, a missing Fresh/Frozen is asked', () {
      var ev = r.evaluate(form1, 2, apply(base(), {
        'pre.chiller.product#1': {'answer': 'Fresh'},
        'pre.chiller.temp#1': {'value': '7'},
        'pre.chiller.product#2': {'answer': 'Frozen'},
        'pre.chiller.temp#2': {'value': '-12'},
      }));
      expect(ev.fails, isEmpty);
      ev = r.evaluate(form1, 2, apply(base(), {'pre.chiller.product#1': null, 'pre.chiller.temp#1': {'value': '3'}}));
      expect(ev.missing, contains('Chiller 1: Fresh or Frozen?'));
    });

    test('the number of chillers may be text; none means no chiller items', () {
      final a = r.evaluate(form1, '2', base());
      final b = r.evaluate(form1, 2, base());
      expect(a.toJson(), equals(b.toJson()));
      expect(r.morningFingerprint(form1, '2', base()), r.morningFingerprint(form1, 2, base()));
      final none = r.evaluate(form1, 0, base());
      expect(none.missing.where((m) => m.startsWith('Chiller')), isEmpty);
    });

    test('lots: non-whole, missing, huge numbers', () {
      expect(r.lotEval({'lot': 'L', 'insp': '1.5', 'fit': '1'}).msg, 'Whole numbers only (0 or more).');
      expect(r.lotEval({'lot': '', 'insp': '1', 'fit': '1'}).ok, isFalse);
      expect(r.lotEval({'lot': 'L', 'insp': 5, 'fit': 3}).msg,
          'Check: fit 3 + dead on arrival 0 + dead in pen 0 = 3, inspected 5.'); // numbers instead of text
      expect(r.lotEval(null).ok, isFalse);
      expect(r.lotEval({'lot': 'L', 'insp': '123456789012345678901', 'fit': '1'}).msg,
          'Check: fit 1 + dead on arrival 0 + dead in pen 0 = 1, inspected 123456789012345680000.');
      expect(r.lotProblem({'doa': '0', 'dip': ' 2 '}), isTrue);
      expect(r.lotProblem({'defects': '  '}), isFalse);
      expect(r.lotProblem({'procedures': 'no'}), isTrue);
    });

    test('decideCheck: verdicts and reasons', () {
      final ok = r.evaluate(form1, 2, base());
      expect(r.decideCheck('maybe', 'x', ok), 'unknown_verdict');
      expect(r.decideCheck('may', null, ok), isNull);
      expect(r.decideCheck('not', '   ', ok), 'reasons_required');
    });

    test('canonicalJson: key order, escaping and unicode as JavaScript/Python', () {
      expect(r.canonicalJson({'b': '1', 'a': ['x', null], 'B': {}}), '{"B":{},"a":["x",null],"b":"1"}');
      expect(r.canonicalJson('a"b\\c\n\t\u0001é\u{1F600}'), '"a\\"b\\\\c\\n\\t\\u0001é\u{1F600}"');
      expect(r.canonicalJson('\ud800'), '"\\ud800"');
      expect(() => r.canonicalJson(5), throwsArgumentError);
    });

    test('canonicalFacts: v2 settings given as numbers are written as text', () {
      final vals = dayValues({'patch': {}}, v2['base_day'] as Map);
      expect(r.morningFingerprint(v2Form({'pre.ster': 5, 'pre.hw': 5}), 2, vals),
          r.morningFingerprint(v2Form({'pre.ster': '5', 'pre.hw': '5'}), 2, vals));
      expect(r.morningFingerprint(v2Form({'pre.ster': 5.0, 'pre.hw': 5}), 2, vals),
          r.morningFingerprint(v2Form({'pre.ster': '5', 'pre.hw': '5'}), 2, vals));
    });

    test('JavaScript number text', () {
      expect(jsNumStr(5.0), '5');
      expect(jsNumStr(-0.0), '0');
      expect(jsNumStr(0.1), '0.1');
      expect(jsNumStr(1e21), '1e+21');
      expect(jsNumStr(1.5e-7), '1.5e-7');
      expect(jsNumStr(0.000001), '0.000001');
      expect(jsNumStr(123456789012345680000.0), '123456789012345680000');
      expect(jsNumber(' 0x1F '), 31);
      expect(jsNumber(''), 0);
      expect(jsNumber('abc').isNaN, isTrue);
    });
  });

  group('MorningRulesImpl (the UI adapter)', () {
    const rules = r.MorningRulesImpl();
    Map<String, dynamic> base() => dayValues({'patch': {}}, v['base_day'] as Map);

    test('one finding per form item, worst level wins', () {
      final f = rules.evaluate(form1, apply(base(), {
        'pre.ster#2': {'number': '2', 'value': '70'},
        'am.dead#1': {'answer': 'yes'},
        'am.water#1': null,
        'pre.soap#1': null,
      }));
      final by = {for (final x in f) x.itemId: x};
      expect(f.length, (form1['items'] as List).length);
      expect(by['pre.ster']!.level, 'fail');
      expect(by['pre.ster']!.message, contains('Sterilizer 2: 70'));
      expect(by['am.dead']!.level, 'warn');
      expect(by['am.water']!.level, 'missing');
      expect(by['pre.soap']!.level, 'missing');
      expect(by['pre.floor']!.level, 'ok');
    });

    test('slot findings colour each reading', () {
      final f = rules.slotFindings(form1, apply(base(), {'pre.ster#2': {'number': '2', 'value': '70'}}));
      final by = {for (final x in f) x.itemId: x.level};
      expect(by['pre.ster#2'], 'fail');
      expect(by['pre.ster#1'], 'ok');
    });

    test('decision state and a whole day record', () {
      final day = {'values': base(), 'chillers': 2};
      final s = rules.decisionState(form1, day);
      expect(s['complete'], isTrue);
      expect(s['mayEnabled'], isTrue);
      expect(s['mayNeedsReasons'], isFalse);
      expect(s['fingerprint'], (v['agreement'] as Map)['all in order']);
      expect(rules.canDecide(form1, day, 'may', ''), isTrue);
      expect(rules.canDecide(form1, day, 'may', '', needsResolution: true), isFalse);
      expect(rules.canDecide(form1, day, 'not', ''), isFalse);
      final bad = rules.decisionState(form1, {'values': apply(base(), {'pre.soap#1': null}), 'chillers': 2});
      expect(bad['mayEnabled'], isFalse);
      expect(bad['notEnabled'], isTrue);
      expect(bad['still_missing'], ['Soap at all hand-wash basins?']);
    });

    test('a v2 day takes its pinned settings (server snapshot wins)', () {
      final vals = dayValues({'patch': {}}, v2['base_day'] as Map);
      final day = {
        'values': vals,
        'chillers': 2,
        'settings': {'pre.ster': 99, 'pre.hw': 99},
        'server': {'settings_snapshot': {'pre.ster': 5, 'pre.hw': 5}},
      };
      expect(rules.fingerprint(form2, day), r.morningFingerprint(v2Form({'pre.ster': 5, 'pre.hw': 5}), 2, vals));
    });

    test('is a MorningRules', () {
      expect(rules, isA<MorningRules>());
    });
  });
}
