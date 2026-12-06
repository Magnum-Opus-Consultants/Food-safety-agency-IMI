// The Production rules (lib/rules/production_rules.dart): the definition as data, the flags (stun over the limit, bleeding below the
// minimum, more carcasses condemned than slaughtered), the stopwatch rounding, the numbers, the next free row, the checks due and the
// open items before "Production complete" (the design's issues()). Invented data only.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_production.dart';
import 'package:imi_inspector/rules/production_rules.dart';

ProductionDef def0() => ProductionDef.parse(rmProductionV1())!;

const lowSetup = {
  'tier': 'low', 'species_group': 'red_meat',
  'lines': [
    {'line_no': 1, 'name': 'Cattle line', 'species': ['Cattle', 'Calves', 'Horses']},
    {'line_no': 2, 'name': 'Sheep and goat line', 'species': ['Sheep', 'Goats']},
  ],
};

ProdEntries entries(Map<String, Map<String, dynamic>> m) => ProdEntries.of(m);

void main() {
  final def = def0();
  final setup = ProdSetup.parse(lowSetup);
  final at9 = DateTime.utc(2026, 11, 29, 7, 0); // 09:00 in South Africa

  group('the definition is data', () {
    test('species, lists, limits, checks and notes come from the definition', () {
      expect(def.code, 'RM-PRODUCTION');
      expect(def.versionNo, 1);
      expect(def.species.map((s) => s.code), ['Cattle', 'Calves', 'Horses', 'Sheep', 'Goats', 'Pigs (porkers)']);
      expect(def.conditions.length, 49);
      expect(def.conditions.last, 'Other');
      expect(def.conditionsSource, 'Schedule 8, red meat (DAFF national form, revised Oct 2014)');
      expect(def.offalItems.length, 11);
      expect(def.stunMax, 60);
      expect(def.stunRegulation, 'red meat regulation 74(1)');
      expect(def.bleedMin, {'Cattle': 8, 'Horses': 8, 'Calves': 6, 'Pigs (porkers)': 6, 'Sheep': 6});
      expect(def.noBleedLimit, ['Goats']);
      expect(def.checksFor('low'), isEmpty);
      expect(def.checksFor('medium').map((c) => c.id), ['ster1', 'bone1', 'ster2', 'bone2']);
      expect(def.checksFor('high').map((c) => c.id), ['ster', 'bone', 'thermo', 'disp']);
      expect(def.notifiableTrigger, ['Brucellosis', 'Lumpy Skin Disease', 'Swine Fever', 'Tuberculosis']);
      expect(def.speciesIndex('Cattle'), 1);
      expect(def.speciesIndex('Pigs (porkers)'), 6);
      expect(def.speciesIndex('Ostrich'), 0);
      expect(def.shortName('Pigs (porkers)'), 'Pigs');
      expect(def.speciesOf('Sheep')!.unitHint, '6 = 1 unit');
      expect(countSlot(2, 4), 204);
      expect(checkSlot(1, 3), 103);
    });

    test('a definition wrapped by the API ({definition: ...}) is read; a body that is not one is not', () {
      expect(ProductionDef.parse({'definition': rmProductionV1()})!.species.length, 6);
      expect(ProductionDef.parse({'detail': 'not found'}), isNull);
      expect(ProductionDef.parse(null), isNull);
    });

    test('set-up: tier and lines; an older server without line_no gets the set-up order', () {
      expect(setup.tier, 'low');
      expect(setup.lines.map((l) => l.lineNo), [1, 2]);
      final old = ProdSetup.parse({
        'lines': [
          {'name': 'A', 'species': ['Cattle']},
          {'name': 'B', 'species': ['Sheep']},
        ]
      });
      expect(old.tier, 'low', reason: 'no tier = low');
      expect(old.lines.map((l) => '${l.lineNo}:${l.name}'), ['1:A', '2:B']);
      expect(ProdSetup.parse({'tier': 'odd'}).tier, 'low');
    });
  });

  group('flags (limits from the definition)', () {
    test('stun-to-bleed: over 60 s is flagged, 60.00 is not; the limit is the definition\'s', () {
      expect(stunOver(60, def), isFalse);
      expect(stunOver(60.01, def), isTrue);
      expect(stunOver(12.5, def), isFalse);
      final poultry = ProductionDef.parse({...rmProductionV1(), 'limits': {'stun_max_seconds': 10}})!;
      expect(stunOver(10.01, poultry), isTrue);
      final none = ProductionDef.parse({...rmProductionV1(), 'limits': <String, dynamic>{}})!;
      expect(stunOver(999, none), isFalse, reason: 'no limit in the definition: no flag');
    });

    test('bleeding: below the minimum is flagged; goats have no limit', () {
      expect(bleedBelow('Cattle', 7.99, def), isTrue);
      expect(bleedBelow('Cattle', 8, def), isFalse);
      expect(bleedBelow('Sheep', 5.99, def), isTrue);
      expect(bleedBelow('Calves', 6, def), isFalse);
      expect(bleedBelow('Goats', 0.5, def), isFalse);
      expect(bleedLimit('Goats', def), isNull);
    });

    test('more whole carcasses condemned than slaughtered', () {
      expect(condemnedMoreThanSlaughtered(3, 4), isTrue);
      expect(condemnedMoreThanSlaughtered(3, 3), isFalse);
      expect(condemnedMoreThanSlaughtered(0, 0), isFalse);
    });
  });

  group('numbers', () {
    test('the stopwatch rounds UP to 0.01 s, never down', () {
      expect(ceilHundredths(60000000), 6000);
      expect(ceilHundredths(60000001), 6001, reason: '60.000001 s shows 60.01 s and is flagged');
      expect(ceilHundredths(61231000), 6124);
      expect(ceilHundredths(1), 1);
      expect(ceilHundredths(0), 0);
      expect(secondsOf(6124), 61.24);
      expect(secondsOf(6000), 60);
      expect(stunOver(secondsOf(ceilHundredths(60000001)), def), isTrue);
    });

    test('typed decimals: a comma becomes a dot, at most 2 decimals, never rounded', () {
      expect(parseDecimal('7,25').value, 7.25);
      expect(parseDecimal('45').value, 45);
      expect(parseDecimal('7.255').error, 'too_many_decimals');
      expect(parseDecimal('abc').error, 'not_a_number');
      expect(parseDecimal('').error, 'empty');
      expect(parseWhole(' 1 200 '), 1200);
      expect(parseWhole('1.5'), isNull);
      expect(parseWhole('-3'), isNull);
    });

    test('shown numbers and units', () {
      expect(fmtNum(1.1669), '1,17');                     // the design's decimal comma (29 Nov 2026)
      expect(fmtNum(12.0), '12');
      expect(fmtNum(0.5), '0,5');
      expect(fmtNum(1250), '1 250');                       // a space between thousands, as the design
      expect(fmtNum(-2.5), '−2,5');
      expect(fmtSec(45), '45,00 s');
      expect(countText(def, {'Cattle': 12, 'Calves': 3}), '15 head = 13,5 units');
      expect(oneCount(def, 'Cattle', 1), '1 head = 1 unit');
      expect(oneCount(def, 'Pigs (porkers)', 8), '8 head = 2 units');
    });

    test('units follow the regulation\'s ratio in the hint ("6 = 1 unit"), as the server counts, not the rounded factor', () {
      expect(oneCount(def, 'Sheep', 60), '60 head = 10 units', reason: 'not 10.002 (60 x 0.1667)');
      expect(oneCount(def, 'Sheep', 600), '600 head = 100 units');
      expect(oneCount(def, 'Goats', 7), '7 head = 1,17 units');
      expect(countText(def, {'Sheep': 60, 'Goats': 6}), '66 head = 11 units');
      expect(def.unitsOf('Sheep', 60), 10);
      final st = speciesTotals(def, setup, entries({
        '$kCount#${countSlot(2, def.speciesIndex('Sheep'))}': {'line': 2, 'species': 'Sheep', 'head': 600},
      }));
      expect(st.single.units, 100);
      // A hint that is not a ratio: the factor is used.
      final odd = ProductionDef.parse({
        ...rmProductionV1(),
        'species': [
          {'code': 'Ostrich', 'label': 'Ostrich', 'unit_factor': 0.4, 'unit_hint': 'see the regulation'},
        ],
      })!;
      expect(odd.unitsOf('Ostrich', 10), 4);
    });

    test('next free row: after the highest in use; the lowest free when 500 is used', () {
      expect(nextFreeRow(entries({}), kCarcass), 1);
      expect(nextFreeRow(entries({'$kCarcass#1': {}, '$kCarcass#2': {}, '$kCarcass#5': {}, '$kOffal#9': {}}), kCarcass), 6);
      expect(nextFreeRow(entries({'$kCarcass#2': {}, '$kCarcass#500': {}}), kCarcass), 1);
      expect(nextFreeRow(entries({for (var i = 1; i <= 500; i++) '$kStun#$i': {}}), kStun), 0);
    });
  });

  group('checks due', () {
    final medium = def.checksFor('medium');
    test('due from the time in "when" (South African time); the definition\'s own due wins', () {
      expect(checkDue(medium[0], DateTime.utc(2026, 11, 29, 5, 59)), isFalse); // 07:59 SA
      expect(checkDue(medium[0], DateTime.utc(2026, 11, 29, 6, 0)), isTrue); // 08:00 SA
      expect(checkDue(medium[2], DateTime.utc(2026, 11, 29, 6, 0)), isFalse); // the 11:00 check
      expect(checkDue(def.checksFor('high')[0], DateTime.utc(2026, 11, 29, 8, 0)), isTrue); // "Every 2 h · next 10:00" at 10:00
      expect(checkDue(const ProdCheck(id: 'x', name: 'x', when: 'Per load', unit: ''), at9), isTrue);
      expect(checkDue(const ProdCheck(id: 'x', name: 'x', when: '23:00', unit: '', due: true), at9), isTrue);
    });
  });

  group('open items (issues)', () {
    List<String> issues(Map<String, Map<String, dynamic>> m, {ProdSetup? s, Set<String> drafts = const {}}) =>
        productionIssues(def: def, setup: s ?? setup, entries: entries(m), openDrafts: drafts, now: at9);

    test('nothing recorded', () {
      expect(issues({}), ['Nothing recorded yet: enter the slaughter count for at least one line. ("None condemned" is recorded when you tap it.)']);
    });

    test('a line with a count needs the post-mortem answer (low tier); answered: nothing open', () {
      final m = {'$kCount#101': {'line': 1, 'species': 'Cattle', 'head': 12}};
      expect(issues(m), ['Cattle line: answer the post-mortem question.']);
      expect(issues({...m, '$kPostMortem#1': {'line': 1, 'answer': 'yes'}}), isEmpty);
    });

    test('condemnations: none slaughtered, more than slaughtered; "none" tapped without a count', () {
      expect(
          issues({
            '$kCount#101': {'line': 1, 'species': 'Cattle', 'head': 2},
            '$kCarcass#1': {'line': 1, 'species': 'Cattle', 'condition': 'Abscessation', 'number': 3},
            '$kOffal#1': {'line': 1, 'species': 'Calves', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 1},
            '$kPostMortem#1': {'line': 1, 'answer': 'yes'},
          }),
          [
            'Cattle line · Cattle: more whole carcasses condemned (3) than slaughtered (2).',
            'Cattle line · Calves: condemnations recorded but no calves slaughtered.',
          ]);
      expect(issues({'$kCarcass#1': {'line': 2, 'species': 'Sheep', 'none': true}}), [
        'Sheep and goat line: enter the slaughter count. "None condemned today" is already recorded.',
        'Sheep and goat line: answer the post-mortem question.',
      ]);
    });

    test('a draft not added yet is named', () {
      expect(issues({'$kCount#204': {'line': 2, 'species': 'Sheep', 'head': 30}, '$kPostMortem#2': {'line': 2, 'answer': 'yes'}},
          drafts: {draftKey('carcass', 2, 'Sheep'), draftKey('offal', 2, 'Goats')}), [
        'Sheep and goat line · Sheep: a carcass entry is not added yet. Tap "Add carcasses" or "Clear".',
        'Sheep and goat line · Goats: an offal entry is not added yet. Tap "Add offal" or "Clear".',
      ]);
    });

    test('medium tier: the checks that are due must be answered (OK or Not OK)', () {
      final medium = ProdSetup.parse({...lowSetup, 'tier': 'medium'});
      final m = {'$kCount#101': {'line': 1, 'species': 'Cattle', 'head': 12}};
      expect(issues(m, s: medium), ['Cattle line: answer the checks that are due.']);
      final answered = {
        ...m,
        '$kCheck#101': {'line': 1, 'check': 'ster1', 'ok': 'yes', 'value': 84},
        '$kCheck#102': {'line': 1, 'check': 'bone1', 'ok': 'no', 'value': 9},
      };
      expect(issues(answered, s: medium), isEmpty, reason: 'the 11:00 checks are not due at 09:00');
    });
  });

  group('totals', () {
    test('per species over all lines; trigger condemnations', () {
      final e = entries({
        '$kCount#101': {'line': 1, 'species': 'Cattle', 'head': 12},
        '$kCount#204': {'line': 2, 'species': 'Sheep', 'head': 60},
        '$kCarcass#1': {'line': 1, 'species': 'Cattle', 'condition': 'Tuberculosis', 'number': 1},
        '$kCarcass#2': {'line': 2, 'species': 'Sheep', 'none': true},
        '$kOffal#1': {'line': 1, 'species': 'Cattle', 'item': 'Livers', 'condition': 'Fascioliasis', 'number': 2},
      });
      final t = speciesTotals(def, setup, e);
      expect(t.map((x) => '${x.species}:${x.head}:${x.carcasses}:${x.offal}:${fmtNum(x.units)}'), ['Cattle:12:1:2:12', 'Sheep:60:0:0:10']);
      expect(triggerCondemnations(def, e).single.data['condition'], 'Tuberculosis');
      expect(e.started, isTrue);
      expect(e.complete, isFalse);
      expect(entries({'$kComplete#1': {'done': true}}).started, isFalse, reason: 'complete alone is not an entry');
    });
  });
}
