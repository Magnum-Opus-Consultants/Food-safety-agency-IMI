// The production definition as the build spec of 29 Nov 2026 fixes it (backend/ledger/data/RM-PRODUCTION-v1.json, served at
// GET /api/v1/production/definition?species_group=red_meat), filled in from Louis's design (CONDITIONS.redmeat, OFFAL_ITEMS, LIM, checksFor,
// NOTIF_TRIGGER, the detTab and sbTab notes), and two invented abattoirs as the set-up gives them. Used by the phone-production tests only.
export const DEF = {
  code: 'RM-PRODUCTION', version_no: 1, species_group: 'red_meat',
  species: [
    { code: 'Cattle', label: 'Cattle', unit_factor: 1, unit_hint: '1 = 1 unit' },
    { code: 'Calves', label: 'Calves', unit_factor: 0.5, unit_hint: '2 = 1 unit' },
    { code: 'Horses', label: 'Horses', unit_factor: 1, unit_hint: '1 = 1 unit' },
    { code: 'Sheep', label: 'Sheep', unit_factor: 0.1667, unit_hint: '6 = 1 unit' },
    { code: 'Goats', label: 'Goats', unit_factor: 0.1667, unit_hint: '6 = 1 unit' },
    { code: 'Pigs (porkers)', label: 'Pigs (porkers)', unit_factor: 0.25, unit_hint: '4 = 1 unit' },
  ],
  conditions: { source: 'Schedule 8, red meat (DAFF national form, revised Oct 2014)', items: [
    'Abnormal Pigmentation', 'Abscessation', 'Anaemia', 'Arthritis', 'Bloodsplashing', 'Brucellosis', 'Bruising/Injuries',
    'Cachexia (emaciation)', 'Contamination', 'Cysticercosis', 'Degeneration', 'Echinococcosis', 'Edema', 'Emphysema',
    'Enteritis/Gastritis', 'Erysipelas', 'Fascioliasis', 'Fever', 'Gangrene', 'Immaturity', 'Insufficient bleeding',
    'Jaundice/Icterus', 'Leptospirosis', 'Lumpy Skin Disease', 'Lymphadenitis (Caseous)', 'Metabolic Diseases', 'Moribund',
    'Oedema', 'Neoplasm/Cancer', 'Necrosis', 'Nephritis/Nephrosis', 'Nodular worms', 'Parafilariasis', 'Pericarditis',
    'Peritonitis/Pleuritis', 'Pigmentation', 'Pneumonia', 'Prolapse', 'Sarcosporidia', 'Septicaemia/toxaemia', 'Skin lesions',
    'Stilesia Hepatica', 'Swine Fever', 'Telangiectasis', 'Toe necrosis', 'Tail bite necrosis', 'Tuberculosis',
    'Wet carcass syndrome', 'Other'] },
  offal_items: ['Heads', 'Kidneys', 'Lungs', 'Spleens', 'Tongues', 'Tripes', 'Hearts', 'Livers', 'Skirts', 'Tails', 'Intestines'],
  limits: {
    stun_max_seconds: 60, stun_regulation: 'red meat regulation 74(1)',
    bleed_unit: 'minutes', bleed_min: { Cattle: 8, Horses: 8, Calves: 6, 'Pigs (porkers)': 6, Sheep: 6 },
    bleed_note: 'Minimum or maximum: to be confirmed with McAuley. Built as red meat regulation 75 reads: an animal may only be dressed after bleeding for AT LEAST 8 minutes (cattle, horses) or 6 minutes (calves, pigs, sheep), so a time BELOW that is flagged. McAuley called these maximums.',
    max_decimals: 2,
  },
  checks: {
    low: [],
    medium: [
      { id: 'ster1', name: 'Sterilizer 82 °C or more', when: '08:00', unit: '°C' },
      { id: 'bone1', name: 'Deep-bone temperature', when: '08:00', unit: '°C' },
      { id: 'ster2', name: 'Sterilizer 82 °C or more', when: '11:00', unit: '°C' },
      { id: 'bone2', name: 'Deep-bone temperature', when: '11:00', unit: '°C' },
    ],
    high: [
      { id: 'ster', name: 'Sterilizer 82 °C or more', when: 'Every 2 h · next 10:00', unit: '°C' },
      { id: 'bone', name: 'Deep-bone temperature', when: 'Every 2 h · next 10:00', unit: '°C' },
      { id: 'thermo', name: 'Thermo-control (chiller)', when: 'Every 4 h · next 12:00', unit: '°C' },
      { id: 'disp', name: 'Dispatch check', when: 'Per load · next 14:00', unit: '' },
    ],
  },
  post_mortem_question: 'Post-mortem inspection done on all carcasses on this line today?',
  notifiable_trigger: ['Brucellosis', 'Lumpy Skin Disease', 'Swine Fever', 'Tuberculosis'],
  detained_note: 'A carcass stays on this list until the vet\'s decision (passed, partially condemned, condemned, conditionally passed) and its date are entered. It may stay open after 10:00 tomorrow without blocking the rest of the record.',
  sampling_note: 'How many animals are sampled, and how often, is to be confirmed (the old SOP-B001 form was a weekly grid).',
};

// Invented abattoirs as the set-up gives them (spec: tier, species_group, lines with line_no in a stable order).
export const SETUP_AB = {
  abattoir_id: 'ab-1', code: 'INV-T', name: 'Abattoir T (invented)', species_group: 'red_meat', tier: 'medium', chiller_count: 2,
  lines: [{ line_no: 1, name: 'Line 1', species: ['Cattle', 'Sheep'] }, { line_no: 2, name: 'Pig line', species: ['Pigs (porkers)'] }],
};
export const LOW_AB = {
  abattoir_id: 'ab-2', code: 'INV-L', name: 'Abattoir L (invented)', species_group: 'red_meat', tier: 'low', chiller_count: 2,
  lines: [{ line_no: 1, name: 'Line 1', species: ['Cattle'] }],
};
