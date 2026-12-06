// The update popup with real release notes (up to 4 lines shown) in its fullest state (installs not allowed), on small phones,
// large text and a phone on its side. INVENTED DATA ONLY.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/rules/morning_rules.dart' show MorningRulesImpl;
import 'package:imi_inspector/ui/app.dart';
import 'package:imi_inspector/ui/app_services.dart';
import 'package:imi_inspector/ui/screens/home_screen.dart';
import 'package:material_ui/material_ui.dart';

import '../ui/update_prompt_test.dart' show PromptRig, apk;
import '../update/update_fakes.dart' show latestFor;
import 'agent_helpers.dart';

const notes = 'This version fixes the Morning decision: the non-conformances raised today are listed, and the box says what '
    '"Slaughter MAY commence" still needs. The sign-in page is centred. Hand-wash and sterilizer readings show their limit.';

void main() {
  setUpAll(() async {
    goldenFileComparator = WriteOnlyComparator();
    await loadFonts();
  });
  for (final k in const [
    Size2('360x640 text1.3', Size(360, 640), scale: 1.3),
    Size2('640x360', Size(640, 360)),
    Size2('360x640', Size(360, 640)),
  ]) {
    testWidgets('update popup with 4 lines of notes, installs not allowed, at $k', (t) async {
      setSize(t, k);
      final pr = PromptRig();
      pr.server.latest = latestFor(apk, notes: notes);
      await pr.imi.signIn('inspector', 'pw');
      pr.platform.allowed = false;
      await t.pumpWidget(RepaintBoundary(
          child: ImiApp(
              services: ServiceBundle(imi: pr.imi, pin: pr.pin, rules: const MorningRulesImpl(), fake: true, updates: pr.updates),
              home: const HomeScreen(freshSignIn: true))));
      await settle(t);
      final first = allExceptions(t);
      await expectLater(find.byKey(const Key('update-prompt')), matchesGoldenFile('update_first_${k.label.replaceAll(' ', '_')}.png'));
      await tapKey(t, 'update-prompt-go');
      expect(find.byKey(const Key('update-prompt-permission')), findsOneWidget);
      final errors = [...first, ...allExceptions(t)];
      await expectLater(find.byKey(const Key('update-prompt')), matchesGoldenFile('update_${k.label.replaceAll(' ', '_')}.png'));
      expect(errors, isEmpty, reason: errors.map((e) => e.toString().split('\n').take(3).join(' ')).join('\n'));
      final go = t.getRect(find.byKey(const Key('update-prompt-go')));
      expect(go.bottom, lessThanOrEqualTo(k.size.height), reason: 'Try again is on screen');
    });
  }
}
