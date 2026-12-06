// An in-memory PIN service for the widget tests (the real PinServiceImpl uses the device store and a slow hash in an isolate).
// INVENTED DATA ONLY.
import '../core/services.dart';

class DevFakePinService implements PinService {
  final Map<String, String> _pins = {};
  final Map<String, int> _fails = {};
  static const maxFails = 5;

  @override
  Future<bool> hasPin(String ownerKey) async => _pins.containsKey(ownerKey);

  @override
  Future<void> setPin(String ownerKey, String pin) async {
    if (!RegExp(r'^\d{4,6}$').hasMatch(pin)) throw ImiException('pin_format', 'Use 4 to 6 digits.');
    _pins[ownerKey] = pin;
    _fails[ownerKey] = 0;
  }

  @override
  Future<bool> checkPin(String ownerKey, String pin) async {
    if (_pins[ownerKey] == pin) {
      _fails[ownerKey] = 0;
      return true;
    }
    _fails[ownerKey] = (_fails[ownerKey] ?? 0) + 1;
    if ((_fails[ownerKey] ?? 0) >= maxFails) _pins.remove(ownerKey);
    return false;
  }

  @override
  Future<int> failsLeft(String ownerKey) async => maxFails - (_fails[ownerKey] ?? 0);

  @override
  Future<void> clear(String ownerKey) async {
    _pins.remove(ownerKey);
    _fails.remove(ownerKey);
  }
}
