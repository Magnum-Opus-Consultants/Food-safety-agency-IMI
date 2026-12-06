// Form v2 (design addendum 08; R19): which form, and which site numbers, the phone judges a day by.
//
// - A day is judged by ITS OWN form version (the one it was opened on), never simply the newest one: a day recorded under v1 stays
//   under v1 after v2 is published (Codex round 1 appendix "form-version handling"). The phone keeps every form it has fetched by id.
// - A v2 day carries the site's reading numbers PINNED when it was opened (the settings snapshot). The server's snapshot wins as soon as
//   the phone has the server's picture of the day; before that (a day opened with no signal) the numbers the phone had in its set-up
//   when it opened the day. A newer set-up never changes a day already open.

export function hasAdjustable(form) {
  return !!(form && form.items && form.items.some((i) => i.kind === 'reading' && i.site_adjustable));
}

// The numbers a NEW day starts with on this phone (null for a form without adjustable items, such as v1).
export function settingsForNewDay(setup, abattoirId, form) {
  if (!hasAdjustable(form)) return null;
  const s = setup && setup.site_settings && setup.site_settings[abattoirId];
  if (s) return { ...s };
  const out = {};
  for (const i of form.items) if (i.kind === 'reading' && i.site_adjustable) out[i.item_key] = Number(i.repeat_min);
  return out;
}

// The day's effective numbers: the server's snapshot when the phone has the server's picture, else what was pinned on this phone.
export function daySettings(day) {
  if (!day) return null;
  if (day.server && 'settings_snapshot' in day.server) return day.server.settings_snapshot ?? null;
  return day.settings ?? null;
}

// The form to judge the day by: its own version (from the phone's forms by id), with the day's numbers. null = not on this phone yet.
export function formForDay(forms, day) {
  if (!day) return null;
  const f = (forms || {})[day.form_version_id];
  if (!f) return null;
  const s = daySettings(day);
  return s === null || s === undefined ? f : { ...f, settings: s };
}
