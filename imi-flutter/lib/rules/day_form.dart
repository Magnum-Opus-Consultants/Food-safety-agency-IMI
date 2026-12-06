// Form v2 (design addendum 08; R19): which form, and which site numbers, the phone judges a day by.
// A port of frontend/lib/phone/dayform.mjs (pure functions; same behaviour).
//
// - A day is judged by ITS OWN form version (the one it was opened on), never simply the newest one.
// - A v2 day carries the site's reading numbers PINNED when it was opened (the settings snapshot). The server's snapshot wins as soon
//   as the phone has the server's picture of the day; before that, the numbers the phone had when it opened the day.

import 'js_compat.dart';

/// True when the form has a reading item the site may adjust (v2).
bool hasAdjustable(Map? form) {
  final items = form == null ? null : form['items'];
  return items is List && items.any((i) => jsProp(i, 'kind') == 'reading' && jsTruthy(jsProp(i, 'site_adjustable')));
}

/// The numbers a NEW day starts with on this phone (null for a form without adjustable items, such as v1).
Map<String, dynamic>? settingsForNewDay(Map? setup, Object? abattoirId, Map? form) {
  if (!hasAdjustable(form)) return null;
  final ss = setup == null ? null : setup['site_settings'];
  final s = ss is Map ? ss[abattoirId] : null;
  if (jsTruthy(s) && s is Map) return {for (final e in s.entries) jsString(e.key): e.value};
  final out = <String, dynamic>{};
  for (final i in form!['items'] as List) {
    if (jsProp(i, 'kind') == 'reading' && jsTruthy(jsProp(i, 'site_adjustable'))) {
      out[jsString(jsProp(i, 'item_key'))] = jsNumber(jsProp(i, 'repeat_min'));
    }
  }
  return out;
}

/// The day's effective numbers: the server's snapshot when the phone has the server's picture, else what was pinned on this phone.
Object? daySettings(Map? day) {
  if (day == null) return null;
  final server = day['server'];
  if (jsTruthy(server) && server is Map && server.containsKey('settings_snapshot')) return server['settings_snapshot'];
  return day['settings'];
}

/// The form to judge [day] by, with the day's numbers. [forms] is keyed by form_version_id. null = not on this phone yet.
Map? formForDay(Map? forms, Map? day) {
  if (day == null) return null;
  final f = (forms ?? const {})[day['form_version_id']];
  if (f is! Map) return null;
  return formWithDaySettings(f, day);
}

/// [form] with [day]'s pinned numbers put on it (unchanged when the day has none).
Map formWithDaySettings(Map form, Map? day) {
  final s = daySettings(day);
  return s == null ? form : {...form, 'settings': s};
}
