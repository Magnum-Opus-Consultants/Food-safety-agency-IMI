// Auto-lock (lib/security/auto_lock.dart): 5 minutes without a touch, or more than 60 s in the background, shows the PIN screen.
import 'package:fake_async/fake_async.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/security/auto_lock.dart';

void main() {
  group('AutoLockController', () {
    test('locks after 5 minutes without a touch, once', () {
      fakeAsync((fa) {
        var locks = 0;
        final c = AutoLockController(onLock: () => locks++, now: () => fa.getClock(DateTime(2026)).now())..start();
        fa.elapse(const Duration(minutes: 4, seconds: 59));
        expect(locks, 0);
        fa.elapse(const Duration(seconds: 1));
        expect(locks, 1);
        fa.elapse(const Duration(minutes: 30));
        expect(locks, 1, reason: 'one lock per idle spell');
        c.dispose();
      });
    });

    test('every touch starts the 5 minutes again', () {
      fakeAsync((fa) {
        var locks = 0;
        final c = AutoLockController(onLock: () => locks++)..start();
        for (var i = 0; i < 10; i++) {
          fa.elapse(const Duration(minutes: 4));
          c.touch();
        }
        expect(locks, 0);
        fa.elapse(const Duration(minutes: 5));
        expect(locks, 1);
        c.dispose();
      });
    });

    test('back within 60 s of going to the background: no lock; after more than 60 s: lock at once', () {
      fakeAsync((fa) {
        var locks = 0;
        final c = AutoLockController(onLock: () => locks++, now: () => fa.getClock(DateTime(2026)).now())..start();
        c.backgrounded();
        fa.elapse(const Duration(seconds: 60));
        c.foregrounded();
        expect(locks, 0);
        c.backgrounded();
        fa.elapse(const Duration(seconds: 61));
        expect(locks, 0, reason: 'nothing happens while away');
        c.foregrounded();
        expect(locks, 1);
        c.dispose();
      });
    });

    test('the idle timer does not run in the background', () {
      fakeAsync((fa) {
        var locks = 0;
        final c = AutoLockController(onLock: () => locks++, now: () => fa.getClock(DateTime(2026)).now())..start();
        fa.elapse(const Duration(minutes: 4));
        c.backgrounded();
        fa.elapse(const Duration(seconds: 30));
        c.foregrounded();
        fa.elapse(const Duration(minutes: 4, seconds: 59));
        expect(locks, 0, reason: 'a fresh 5 minutes after coming back');
        fa.elapse(const Duration(seconds: 1));
        expect(locks, 1);
        c.dispose();
      });
    });

    test('canLock false (nobody signed in): nothing happens', () {
      fakeAsync((fa) {
        var locks = 0;
        final c = AutoLockController(onLock: () => locks++, canLock: () => false)..start();
        fa.elapse(const Duration(minutes: 10));
        expect(locks, 0);
        c.dispose();
      });
    });
  });

  group('AutoLock widget', () {
    testWidgets('touches keep it open; idle locks; touches still reach the app', (tester) async {
      var locks = 0, taps = 0;
      await tester.pumpWidget(Directionality(
        textDirection: TextDirection.ltr,
        child: AutoLock(
          onLock: () => locks++,
          child: GestureDetector(behavior: HitTestBehavior.opaque, onTap: () => taps++, child: const SizedBox.expand()),
        ),
      ));
      await tester.pump(const Duration(minutes: 4));
      await tester.tapAt(const Offset(10, 10));
      await tester.pump(const Duration(minutes: 4));
      expect(locks, 0);
      expect(taps, 1);
      await tester.pump(const Duration(minutes: 1, seconds: 1));
      expect(locks, 1);
    });

    testWidgets('background longer than 60 s locks on return', (tester) async {
      var locks = 0;
      var clock = DateTime(2026, 11, 26, 8);
      await tester.pumpWidget(AutoLock(onLock: () => locks++, now: () => clock, child: const SizedBox()));
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      clock = clock.add(const Duration(seconds: 90));
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      expect(locks, 1);
    });
  });
}
