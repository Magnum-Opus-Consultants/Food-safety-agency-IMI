// What an inspector does, checked on RealishFake (the real services' derived keys). These PASS. INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/fake_services.dart';
import 'package:imi_inspector/core/services.dart';
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart' show pinOwner;
import 'package:imi_inspector/ui/screens/day_screen.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:imi_inspector/ui/screens/pin_screen.dart';
import 'package:imi_inspector/ui/screens/sign_in_screen.dart';
import 'package:imi_inspector/ui/words.dart';
import 'package:material_ui/material_ui.dart';

import 'agent_helpers.dart';

const phone = Size2('390x844', Size(390, 844));

/// Sign-in refusals as the real services give them.
class RefusingFake extends RealishFake {
  @override
  Future<Session> signIn(String login, String password) async {
    if (login == 'offline') throw ImiException('network', 'No signal.');
    if (password == 'wrong') throw ImiException('auth', 'Sign-in refused.');
    if (login == 'locked') throw ImiException('too_many_tries', 'Too many.');
    return super.signIn(login, password);
  }
}

class RefusingRig extends ARig {
  final _refusing = RefusingFake();
  @override
  RefusingFake get imi => _refusing;
}

Map<String, dynamic> lastSent(ARig r, String type) => r.imi.sent.lastWhere((m) => m['type'] == type)['payload'] as Map<String, dynamic>;

Future<void> raiseVia(WidgetTester t, String level, {String? rtype, String? person, String recipient = '', String imm = 'Done'}) async {
  await tapKey(t, 'raise-nc');
  await settle(t);
  await tapKey(t, 'sev-$level');
  await tapKey(t, 'area-Lairage');
  await tapKey(t, 'cat-Hygiene');
  await typeAndLeave(t, 'nc-desc', '$level test description');
  if (imm.isNotEmpty) await typeAndLeave(t, 'nc-imm', imm);
  if (rtype != null) await tapKey(t, 'rtype-$rtype');
  if (person != null) {
    await t.tap(find.byKey(const Key('nc-staff-pick')));
    await settle(t);
    await t.tap(find.textContaining(person).last);
    await settle(t);
  }
  if (recipient.isNotEmpty) await typeAndLeave(t, 'nc-recipient', recipient);
  await tapKey(t, 'nc-save');
  await settle(t);
}

void main() {
  // ---------------------------------------------------------------- sign in
  for (final k in const [Size2('360x640', Size(360, 640)), Size2('1280x800 text1.3', Size(1280, 800), scale: 1.3)]) {
    testWidgets('sign in: refusals in plain words, the card centred, at $k', (t) async {
      setSize(t, k);
      final r = RefusingRig();
      await pumpApp(t, r, const SignInScreen());
      clean(t, 'sign in');
      final card = t.getRect(find.byKey(const Key('sign-in-title')));
      expect(card.center.dx, closeTo(k.size.width / 2, 2), reason: 'centred');
      // ignore: avoid_print
      print('SIGNIN $k: button bottom ${t.getRect(find.byKey(const Key('sign-in-go'))).bottom}, title top ${card.top}');
      expect(t.getRect(find.byKey(const Key('sign-in-go'))).bottom, lessThanOrEqualTo(k.size.height + 0.5), reason: 'Sign in reachable without scrolling');
      for (final (login, pw, words) in const [
        ('inspector', 'wrong', 'Login Particulars Entered is Not Correct'),
        ('offline', 'pw', 'No signal. Signing in needs signal the first time.'),
        ('locked', 'pw', 'Too many wrong tries. Wait 15 minutes, then try again.'),
      ]) {
        await t.enterText(find.byKey(const Key('login')), login);
        await t.enterText(find.byKey(const Key('password')), pw);
        await tapKey(t, 'sign-in-go');
        expect(find.text(words), findsOneWidget);
        await tapKey(t, 'sign-in-alert-ok');
        expect(find.text('Sign in'), findsWidgets, reason: 'the button is not left spinning');
      }
      clean(t, 'refusals');
    });
  }

  // ---------------------------------------------------------------- PIN
  testWidgets('PIN: the two entries differ -> choose again; 5 wrong PINs -> sign in with the reason; the days are kept', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await pumpApp(t, r, const PinScreen(set: true));
    for (final pin in ['1234', '5678']) {
      for (final d in pin.split('')) {
        await t.tap(find.byKey(Key('pin-key-$d')));
      }
      await tapKey(t, 'pin-ok');
    }
    expect(find.text('The two PINs differ. Choose the PIN again.'), findsOneWidget);
    expect(find.text('Choose a PIN'), findsOneWidget);

    await r.pin.setPin(pinOwner(r.imi.session), '1234');
    await t.pumpWidget(const SizedBox());
    await pumpApp(t, r, const PinScreen(set: false));
    for (var i = 0; i < 5; i++) {
      for (final d in '9999'.split('')) {
        await t.tap(find.byKey(Key('pin-key-$d')));
      }
      await tapKey(t, 'pin-ok');
    }
    await settle(t);
    expect(find.byType(SignInScreen), findsOneWidget);
    expect(find.textContaining('Too many wrong PINs'), findsOneWidget);
    expect(r.imi.session, isNull);
    expect((await r.imi.day(rid)).recordId, rid, reason: 'the day stays on the device');
    clean(t, 'pin');
  });

  // ---------------------------------------------------------------- NC: levels and recipients
  testWidgets('raise NC: Minor/Major/Critical, abattoir/supplier/service provider/FSA staff (linked to the person picked)', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await pumpApp(t, r, DayScreen(recordId: rid));

    await raiseVia(t, 'Minor', imm: '');
    var p = lastSent(r, 'nc.raise');
    expect(p['level'], 'Minor');
    expect(p['recipient_type'], 'abattoir');
    expect(p.containsKey('immediate_action'), isFalse, reason: 'optional for a Minor');

    await raiseVia(t, 'Major', rtype: 'supplier', recipient: 'Livestock transport Co, driver');
    p = lastSent(r, 'nc.raise');
    expect([p['level'], p['recipient_type'], p['recipient']], ['Major', 'supplier', 'Livestock transport Co, driver']);

    await raiseVia(t, 'Major', rtype: 'service_provider', recipient: 'Pest control, technician');
    expect(lastSent(r, 'nc.raise')['recipient_type'], 'service_provider');

    await raiseVia(t, 'Critical', rtype: 'fsa_staff', person: 'Sam Vet');
    p = lastSent(r, 'nc.raise');
    expect([p['level'], p['recipient_type'], p['recipient_person_id']], ['Critical', 'fsa_staff', 'p-1']);
    expect(p.containsKey('recipient'), isFalse, reason: 'a picked person is not sent as free text');
    expect(p['due_on'], todaySa(), reason: 'a Critical is due today by default');

    // Major without immediate action: Save stays off and says why.
    await tapKey(t, 'raise-nc');
    await settle(t);
    await tapKey(t, 'sev-Major');
    await tapKey(t, 'area-Lairage');
    await tapKey(t, 'cat-Hygiene');
    await typeAndLeave(t, 'nc-desc', 'x');
    expect(enabled(t, find.byKey(const Key('nc-save'))), isFalse);
    expect(find.textContaining('immediate action for Major and Critical'), findsOneWidget);
    // Critical: the notice says it does not stop the line.
    await tapKey(t, 'sev-Critical');
    expect(find.textContaining("It does not stop the line by itself: that is the inspector's and the vet's call."), findsWidgets);
    clean(t, 'nc');
  });

  // ---------------------------------------------------------------- Back with the keyboard up
  testWidgets('a lot\'s "Action taken" and a reading typed and left with Back are saved', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await r.imi.setAnswer(rid, 'am.lot#1', problemLot());
    await r.imi.setAnswer(rid, 'pre.hw#1', {'number': 'H1', 'value': ''});
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Ante-mortem');
    await typeOnly(t, 'lot-action-1', 'Condemned; vet informed');
    await t.binding.handlePopRoute();
    await settle(t);
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Hand-wash basins');
    await typeOnly(t, 'pre.hw#1-t', '45');
    await t.binding.handlePopRoute();
    await settle(t);
    final v = (await r.imi.day(rid)).data['values'] as Map;
    expect((v['am.lot#1'] as Map)['action'], 'Condemned; vet informed');
    expect((v['pre.hw#1'] as Map)['value'], '45');
  });

  // ---------------------------------------------------------------- production lock, Critical, out of date
  testWidgets('may NOT locks Production; a Critical locks nothing; out of date after a change; MAY unlocks', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await put(r.imi, rid, morningExceptHwAndLot(2));
    for (var s = 1; s <= 5; s++) {
      await r.imi.setAnswer(rid, 'pre.hw#$s', {'number': 'H$s', 'value': '45'});
    }
    await r.imi.setAnswer(rid, 'am.lot#1', problemLot(action: 'Removed'));
    await r.imi.decide(rid, may: false, reasons: 'test');
    await r.imi.raiseNonConformance(rid, level: 'Critical', description: 'Critical test', extra: {'immediate_action': 'x'});
    await pumpApp(t, r, DayScreen(recordId: rid));
    expect(find.byKey(const Key('holds')), findsOneWidget, reason: 'the open Critical is shown');
    expect(find.text('Locked'), findsOneWidget);
    await tapKey(t, 'part-production');
    expect(find.byKey(const Key('prod-instruction')), findsOneWidget);
    popTop(t);
    await settle(t);

    // Resolve and record MAY with the Critical still open.
    await r.imi.send(rid, 'resolution.record', {'text': 'fixed'});
    await r.imi.decide(rid, may: true);
    await r.imi.syncNow();
    await settle(t);
    expect(find.text('Locked'), findsNothing);
    expect(find.byKey(const Key('holds')), findsOneWidget, reason: 'the Critical stays open; it did not block MAY');

    // A change after the MAY: out of date everywhere.
    await r.imi.setAnswer(rid, 'pre.drains#1', no);
    await r.imi.syncNow();
    await settle(t);
    expect(find.textContaining('is out of date. Record it again.'), findsOneWidget);
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Decision');
    expect(find.textContaining('Out of date: the inspection changed after the decision'), findsOneWidget);
    popTop(t);
    await settle(t);
    await tapKey(t, 'part-eod');
    expect(find.text('Answers changed after the decision — record it again.'), findsOneWidget);
    clean(t, 'lock');
  });

  // ---------------------------------------------------------------- end of day, read-only
  testWidgets('end of day: the pad with a current MAY; submitted: read-only everywhere, NC goes to the regional manager', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await put(r.imi, rid, morningExceptHwAndLot(2));
    for (var s = 1; s <= 5; s++) {
      await r.imi.setAnswer(rid, 'pre.hw#$s', {'number': 'H$s', 'value': '45'});
    }
    await r.imi.setAnswer(rid, 'am.lot#1', problemLot(action: 'Removed'));
    await r.imi.decide(rid, may: true);
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-eod');
    expect(find.byKey(const Key('eod-blocked')), findsNothing);
    expect(find.text('Sign with your finger first.'), findsOneWidget);
    expect(enabled(t, find.byKey(const Key('eod-submit'))), isFalse);
    popTop(t);
    await settle(t);

    await r.imi.closeDaySigned(rid, signaturePng: 'data:image/png;base64,x', otherIssues: 'Low water pressure');
    await r.imi.syncNow();
    await settle(t);
    expect(find.textContaining('Submitted'), findsWidgets);
    await tapKey(t, 'part-morning');
    expect(find.text('This day is submitted. Shown read-only.'), findsOneWidget);
    final yesBtn = t.widget<OutlinedButton>(find.byKey(const Key('yn-pre.facility-yes')));
    expect(yesBtn.onPressed, isNull, reason: 'answers cannot be changed');
    await tapKey(t, 'sec-Decision');
    expect(find.byKey(const Key('dec-record')), findsNothing);
    popTop(t);
    await settle(t);
    await tapKey(t, 'raise-nc');
    expect(find.descendant(of: find.byType(SnackBar), matching: find.textContaining('goes through the regional manager')), findsOneWidget);
    clean(t, 'eod');
  });

  // ---------------------------------------------------------------- fewer readings than the abattoir's number
  testWidgets('3 hand-wash readings of the abattoir\'s 5: MAY stays off and the box says so; may NOT can be recorded', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await put(r.imi, rid, morningExceptHwAndLot(2));
    for (var s = 1; s <= 3; s++) {
      await r.imi.setAnswer(rid, 'pre.hw#$s', {'number': 'H$s', 'value': '45'});
    }
    await r.imi.setAnswer(rid, 'am.lot#1', problemLot(action: 'Removed'));
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Hand-wash basins');
    expect(find.text('Hand-wash basin 5'), findsOneWidget, reason: 'rows for the abattoir\'s number are shown');
    await tapKey(t, 'sec-Decision');
    expect(find.text("Fewer readings than the abattoir's own number:"), findsOneWidget);
    expect(find.textContaining('At least 5 readings (3 so far)'), findsWidgets);
    expect(enabled(t, find.byKey(const Key('dec-may'))), isFalse);
    await tapKey(t, 'dec-not');
    await typeAndLeave(t, 'dec-reasons', 'Two basins out of order');
    await tapKey(t, 'dec-record');
    expect((((await r.imi.day(rid)).data['decisions'] as List).last as Map)['verdict'], 'not');
    clean(t, 'short');
  });

  // ---------------------------------------------------------------- chillers
  testWidgets('chiller: the temperature needs Fresh/Frozen first; over the limit is red', (t) async {
    setSize(t, phone);
    final r = ARig();
    final rid = await openToday(r);
    await pumpApp(t, r, DayScreen(recordId: rid));
    await tapKey(t, 'part-morning');
    await tapKey(t, 'sec-Chillers');
    await typeAndLeave(t, 'ch1-temp', '9.5');
    expect(find.textContaining('first'), findsWidgets);
    await tapKey(t, 'ch1-pre.chiller.product-Fresh');
    expect(find.textContaining('Over the limit: 9,5'), findsOneWidget);
    clean(t, 'chillers');
  });

  // ---------------------------------------------------------------- sign out
  testWidgets('sign out from the drawer, after the confirm', (t) async {
    setSize(t, phone);
    final r = ARig();
    await r.imi.signIn('inspector', 'pw');
    await r.pin.setPin(pinOwner(r.imi.session), '1234');
    await t.pumpWidget(ImiApp(services: r.bundle, home: const HomeScreen()));
    await settle(t);
    await t.tap(find.byTooltip('Open navigation menu'));
    await settle(t);
    await tapKey(t, 'sign-out');
    await tapKey(t, 'sign-out-yes');
    await settle(t);
    expect(find.byType(SignInScreen), findsOneWidget);
    expect(r.imi.session, isNull);
    expect(FakeServices.abattoirList, isNotEmpty);
    clean(t, 'sign out');
  });
}
