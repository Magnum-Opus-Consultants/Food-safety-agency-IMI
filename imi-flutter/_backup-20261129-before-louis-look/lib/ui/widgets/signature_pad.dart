// A finger signature box. toPngDataUrl() gives 'data:image/png;base64,...' as the server expects for the close.
import 'dart:convert';
import 'dart:ui' as ui;

import 'package:flutter/gestures.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/tokens.dart';

class SignatureController extends ChangeNotifier {
  final List<List<Offset>> strokes = [];
  Size size = const Size(320, 160);
  bool get isEmpty => strokes.every((s) => s.length < 2);

  void start(Offset o) {
    strokes.add([o]);
    notifyListeners();
  }

  void extend(Offset o) {
    if (strokes.isEmpty) strokes.add([]);
    strokes.last.add(o);
    notifyListeners();
  }

  void clear() {
    strokes.clear();
    notifyListeners();
  }

  Future<String?> toPngDataUrl() async {
    if (isEmpty) return null;
    final rec = ui.PictureRecorder();
    final canvas = Canvas(rec);
    canvas.drawRect(Offset.zero & size, Paint()..color = Colors.white);
    _paintStrokes(canvas, strokes, Colors.black);
    final img = await rec.endRecording().toImage(size.width.ceil(), size.height.ceil());
    final bytes = await img.toByteData(format: ui.ImageByteFormat.png);
    if (bytes == null) return null;
    return 'data:image/png;base64,${base64Encode(bytes.buffer.asUint8List())}';
  }
}

void _paintStrokes(Canvas canvas, List<List<Offset>> strokes, Color color) {
  final p = Paint()
    ..color = color
    ..strokeWidth = 3
    ..strokeCap = StrokeCap.round
    ..style = PaintingStyle.stroke;
  for (final s in strokes) {
    if (s.length < 2) continue;
    final path = Path()..moveTo(s.first.dx, s.first.dy);
    for (final o in s.skip(1)) {
      path.lineTo(o.dx, o.dy);
    }
    canvas.drawPath(path, p);
  }
}

class SignaturePad extends StatelessWidget {
  final SignatureController controller;
  const SignaturePad({super.key, required this.controller});
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    // At most 560 x 180 (a signature needs no more), held at the start of the column.
    return LayoutBuilder(
      builder: (context, box) {
        final w = (box.maxWidth.isFinite ? box.maxWidth : 320.0).clamp(0.0, 560.0);
        const h = 180.0;
        controller.size = Size(w, h);
        return Align(
          alignment: AlignmentDirectional.centerStart,
          widthFactor: 1,
          heightFactor: 1,
          child: Container(
            key: const Key('sig-pad'),
            width: w,
            height: h,
            decoration: BoxDecoration(
              color: c.chip,
              borderRadius: BorderRadius.circular(ImiSize.radius),
              border: Border.all(color: c.line, width: 1.5),
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(ImiSize.radius),
              // A touch that starts in the box always signs: the box claims the gesture at once, so the page around it does not
              // scroll on an up-or-down stroke (found on the tablet: signing scrolled the page instead of drawing).
              child: RawGestureDetector(
                gestures: {
                  _EagerPanRecognizer: GestureRecognizerFactoryWithHandlers<_EagerPanRecognizer>(
                    () => _EagerPanRecognizer(),
                    (r) {
                      r.dragStartBehavior = DragStartBehavior.down;
                      r.onStart = (d) => controller.start(d.localPosition);
                      r.onUpdate = (d) => controller.extend(d.localPosition);
                    },
                  ),
                },
                child: ListenableBuilder(
                  listenable: controller,
                  builder: (context, _) => CustomPaint(painter: _SigPainter(controller.strokes, c.ink), size: Size(w, h)),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

/// A pan that wins the gesture arena as soon as the finger touches down (ahead of the page's scroll).
class _EagerPanRecognizer extends PanGestureRecognizer {
  @override
  void addAllowedPointer(PointerDownEvent event) {
    super.addAllowedPointer(event);
    resolve(GestureDisposition.accepted);
  }
}

class _SigPainter extends CustomPainter {
  final List<List<Offset>> strokes;
  final Color color;
  _SigPainter(this.strokes, this.color);
  @override
  void paint(Canvas canvas, Size size) => _paintStrokes(canvas, strokes, color);
  @override
  bool shouldRepaint(_SigPainter old) => true;
}
