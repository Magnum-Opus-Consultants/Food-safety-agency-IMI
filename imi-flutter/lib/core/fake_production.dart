// The red meat production definition (RM-PRODUCTION v1) as the Production build spec of 29 Nov 2026 gives it, with the real lists of
// Louis's design (IMI phone - three-part day (12 Nov 2026).html: CONDITIONS.redmeat, OFFAL_ITEMS, LIM, REG_STUN, checksFor,
// UNIT_FACTOR, NOTIF_TRIGGER, the detTab and sbTab notes). Used by FakeServices and the tests. Invented abattoirs only.
import 'dart:convert';

const rmProductionV1Json = r'''
{
 "code": "RM-PRODUCTION",
 "version_no": 1,
 "species_group": "red_meat",
 "species": [
  {"code": "Cattle", "label": "Cattle", "unit_factor": 1, "unit_hint": "1 = 1 unit"},
  {"code": "Calves", "label": "Calves", "unit_factor": 0.5, "unit_hint": "2 = 1 unit"},
  {"code": "Horses", "label": "Horses", "unit_factor": 1, "unit_hint": "1 = 1 unit"},
  {"code": "Sheep", "label": "Sheep", "unit_factor": 0.1667, "unit_hint": "6 = 1 unit"},
  {"code": "Goats", "label": "Goats", "unit_factor": 0.1667, "unit_hint": "6 = 1 unit"},
  {"code": "Pigs (porkers)", "label": "Pigs (porkers)", "unit_factor": 0.25, "unit_hint": "4 = 1 unit"}
 ],
 "conditions": {"source": "Schedule 8, red meat (DAFF national form, revised Oct 2014)", "items": [
  "Abnormal Pigmentation", "Abscessation", "Anaemia", "Arthritis", "Bloodsplashing", "Brucellosis", "Bruising/Injuries",
  "Cachexia (emaciation)", "Contamination", "Cysticercosis", "Degeneration", "Echinococcosis", "Edema", "Emphysema",
  "Enteritis/Gastritis", "Erysipelas", "Fascioliasis", "Fever", "Gangrene", "Immaturity", "Insufficient bleeding",
  "Jaundice/Icterus", "Leptospirosis", "Lumpy Skin Disease", "Lymphadenitis (Caseous)", "Metabolic Diseases", "Moribund",
  "Oedema", "Neoplasm/Cancer", "Necrosis", "Nephritis/Nephrosis", "Nodular worms", "Parafilariasis", "Pericarditis",
  "Peritonitis/Pleuritis", "Pigmentation", "Pneumonia", "Prolapse", "Sarcosporidia", "Septicaemia/toxaemia", "Skin lesions",
  "Stilesia Hepatica", "Swine Fever", "Telangiectasis", "Toe necrosis", "Tail bite necrosis", "Tuberculosis",
  "Wet carcass syndrome", "Other"]},
 "offal_items": ["Heads", "Kidneys", "Lungs", "Spleens", "Tongues", "Tripes", "Hearts", "Livers", "Skirts", "Tails", "Intestines"],
 "limits": {
  "stun_max_seconds": 60, "stun_regulation": "red meat regulation 74(1)",
  "bleed_unit": "minutes", "bleed_min": {"Cattle": 8, "Horses": 8, "Calves": 6, "Pigs (porkers)": 6, "Sheep": 6},
  "bleed_note": "Minimum or maximum: to be confirmed with McAuley. Built as red meat regulation 75 reads: an animal may only be dressed after bleeding for AT LEAST 8 minutes (cattle, horses) or 6 minutes (calves, pigs, sheep), so a time BELOW that is flagged. McAuley called these maximums.",
  "max_decimals": 2
 },
 "checks": {
  "low": [],
  "medium": [
   {"id": "ster1", "name": "Sterilizer 82 °C or more", "when": "08:00", "unit": "°C"},
   {"id": "bone1", "name": "Deep-bone temperature", "when": "08:00", "unit": "°C"},
   {"id": "ster2", "name": "Sterilizer 82 °C or more", "when": "11:00", "unit": "°C"},
   {"id": "bone2", "name": "Deep-bone temperature", "when": "11:00", "unit": "°C"}
  ],
  "high": [
   {"id": "ster", "name": "Sterilizer 82 °C or more", "when": "Every 2 h · next 10:00", "unit": "°C"},
   {"id": "bone", "name": "Deep-bone temperature", "when": "Every 2 h · next 10:00", "unit": "°C"},
   {"id": "thermo", "name": "Thermo-control (chiller)", "when": "Every 4 h · next 12:00", "unit": "°C"},
   {"id": "disp", "name": "Dispatch check", "when": "Per load · next 14:00", "unit": ""}
  ]
 },
 "post_mortem_question": "Post-mortem inspection done on all carcasses on this line today?",
 "notifiable_trigger": ["Brucellosis", "Lumpy Skin Disease", "Swine Fever", "Tuberculosis"],
 "detained_note": "A carcass stays on this list until the vet's decision (passed, partially condemned, condemned, conditionally passed) and its date are entered. It may stay open after 10:00 tomorrow without blocking the rest of the record. Who enters the vet's decision: to be confirmed.",
 "sampling_note": "How many animals are sampled, and how often, is to be confirmed (the old SOP-B001 form was a weekly grid)."
}
''';

/// A fresh copy of the definition (callers may change their copy).
Map<String, dynamic> rmProductionV1() => (jsonDecode(rmProductionV1Json) as Map).cast<String, dynamic>();
