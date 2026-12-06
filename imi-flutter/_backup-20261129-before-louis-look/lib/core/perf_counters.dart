// Debug-only counters for the performance tests (test/perf): how often the rules run, how often a widget builds, how often the
// screens read the services. Always bumped inside assert(...), so a release build never runs them.
class PerfCounters {
  PerfCounters._();
  static final Map<String, int> _counts = {};

  /// Adds one to [key]. Returns true so it can sit inside an assert: `assert(PerfCounters.bump('x'));`.
  static bool bump(String key) {
    _counts[key] = (_counts[key] ?? 0) + 1;
    return true;
  }

  static int of(String key) => _counts[key] ?? 0;
  static void reset() => _counts.clear();
  static Map<String, int> snapshot() => Map.of(_counts);
}
