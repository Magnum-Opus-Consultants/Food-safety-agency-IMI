// One way to run a service call from a screen: plain message on failure; a refused sign-in sends the person to Sign in again.
import 'package:material_ui/material_ui.dart';

import '../../core/services.dart';
import '../words.dart';
import 'sign_in_screen.dart';

Future<T?> guarded<T>(BuildContext context, Future<T> Function() run, {String? done}) async {
  final messenger = ScaffoldMessenger.maybeOf(context);
  final nav = Navigator.of(context);
  try {
    final r = await run();
    if (done != null) messenger?.showSnackBar(SnackBar(content: Text(done)));
    return r;
  } on ImiException catch (e) {
    if (isAuthRefusal(e.code)) {
      nav.pushAndRemoveUntil(
        MaterialPageRoute(builder: (_) => const SignInScreen(message: 'Your sign-in is no longer valid. Sign in again (needs signal).')),
        (_) => false,
      );
      return null;
    }
    messenger?.showSnackBar(SnackBar(content: Text(plainError(e)), duration: const Duration(seconds: 6)));
    return null;
  } catch (e) {
    messenger?.showSnackBar(SnackBar(content: Text(plainError(e))));
    return null;
  }
}
