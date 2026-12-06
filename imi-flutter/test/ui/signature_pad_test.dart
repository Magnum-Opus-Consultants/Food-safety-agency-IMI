// Found on the tablet: an up-or-down signing stroke scrolled the End of day page instead of drawing.
import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/ui/theme/tokens.dart';
import 'package:imi_inspector/ui/widgets/signature_pad.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('a vertical stroke inside the signature box draws, and the page around it does not scroll', (t) async {
    final ctl = SignatureController();
    final scroll = ScrollController();
    await t.pumpWidget(MaterialApp(
      theme: imiTheme(Brightness.light),
      home: Scaffold(
        body: ListView(controller: scroll, children: [
          const SizedBox(height: 200),
          Padding(padding: const EdgeInsets.all(16), child: SignaturePad(controller: ctl)),
          const SizedBox(height: 2000),
        ]),
      ),
    ));
    final pad = find.byKey(const Key('sig-pad'));
    final c = t.getCenter(pad);
    final g = await t.startGesture(c + const Offset(-40, 50));
    for (var i = 1; i <= 10; i++) {
      await g.moveBy(const Offset(4, -10)); // mostly upward, like a natural stroke
      await t.pump();
    }
    await g.up();
    await t.pump();
    expect(ctl.isEmpty, isFalse, reason: 'the stroke must draw');
    expect(scroll.offset, 0, reason: 'the page must not scroll while signing');
    // Outside the box the page still scrolls.
    await t.dragFrom(const Offset(400, 60), const Offset(0, -300)); // starts above the box
    await t.pump();
    expect(scroll.offset, greaterThan(0));
  });
}
