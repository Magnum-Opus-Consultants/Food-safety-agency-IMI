import 'package:material_ui/material_ui.dart';

import 'ui/app.dart';
import 'ui/wiring.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(ImiApp(services: buildServices()));
}
