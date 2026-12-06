"""The evaluation forms as versioned data: version 1 of each form, FROZEN here (Louis's office design, 6 Nov 2026: FORMS, MF_FORMS and
FORM_REGISTER, taken word for word from the design file). A changed form is a NEW version in a new migration; an evaluation keeps the
version it was filled in on. Older migrations are never edited.

Built (filled in on screen): croc (Crocodile meat inspectors' evaluation, SOP-MSA-CM-C004 V5, /74), poul (Poultry meat examiners' evaluation
PME I / II, SOP-MSA-PM-B004-1 V1, /43), ost (Ostrich meat examiners' evaluation, /47). Received but not built (the design: "not built into
this mock-up yet"): rm (red meat inspector, SOP-MSA-RM-B004 V5, 104 points; only the questions the design names) and pmi (poultry meat
inspector, 98 points). Item codes follow the design's formItems(): croc section A by the printed number (A.1.1), every other item
<section>.<number in the section>; an item may be N/A when its section allows N/A or its text carries a *.
"""
import hashlib
import json

from django.db import migrations

FORMS = json.loads(r'''[
 {
  "code": "croc",
  "label": "Crocodile meat inspector (SOP-MSA-CM-C004 V5)",
  "species": "C",
  "grades": "MI",
  "order": 1,
  "form_no": "SOP-MSA-CM-C004 V5",
  "built": true,
  "total": 74,
  "content": {
   "title": "Crocodile meat inspectors' evaluation (periodic monitoring)",
   "header": "Abattoir name, registration no., grade (low or high throughput), export approved yes/no, date of evaluation, designation (Meat Inspector), name, signature.",
   "naNote": "N/A items in Section C are left out of the total (confirmed by McAuley, 5 Nov 2026).",
   "bandNote": "The form's printed bands read \"85-89%\" for training, which overlaps \"86-90%\" (a typing error; the ostrich form says 81-85). The one shared band table is used instead (Louis, 3 Nov 2026); flagged to McAuley.",
   "doc": [
    "SOP-MSA-CM-C004",
    "V5",
    "1 December 2024",
    "1 January 2025"
   ],
   "sections": [
    {
     "id": "A",
     "title": "Section A: Ante-mortem, harvesting and receiving",
     "max": 24,
     "na": false,
     "groups": [
      {
       "h": "1 Is the inspector able to identify (at the farm of origin, before harvesting):",
       "items": [
        {
         "code": "A.1.1",
         "t": "1.1 Crocodiles suffering from diseases, moribund or unhealthy",
         "na": false
        },
        {
         "code": "A.1.2",
         "t": "1.2 Injured crocodiles in obvious pain needing emergency or preferential slaughter",
         "na": false
        },
        {
         "code": "A.1.3",
         "t": "1.3 Abnormal symptoms and suspicious behaviour",
         "na": false
        },
        {
         "code": "A.1.4",
         "t": "1.4 Zoonotic, contagious or controlled diseases (Animal Diseases Act, 1984)",
         "na": false
        },
        {
         "code": "A.1.5",
         "t": "1.5 High contamination risk (septic, excessively soiled)",
         "na": false
        },
        {
         "code": "A.1.6",
         "t": "1.6 Dead, dying or rejected crocodiles not to be harvested for human consumption",
         "na": false
        }
       ]
      },
      {
       "h": "2 Harvesting, bleeding and transport: does the inspector verify:",
       "items": [
        {
         "code": "A.2.1",
         "t": "2.1 Killed by free projectile or another PEO-approved method in the pond or holding pen",
         "na": false
        },
        {
         "code": "A.2.2",
         "t": "2.2 Steps to avoid stressing the others (humane)",
         "na": false
        },
        {
         "code": "A.2.3",
         "t": "2.3 Hung by the tail for bleeding within 5 minutes after killing",
         "na": false
        },
        {
         "code": "A.2.4",
         "t": "2.4 Transport in an enclosed dust-free vehicle, at the abattoir within 1 hour (refrigerated if longer)",
         "na": false
        },
        {
         "code": "A.2.5",
         "t": "2.5 Harvesting date, batch numbers and destination recorded per batch",
         "na": false
        }
       ]
      },
      {
       "h": "3 Receiving:",
       "items": [
        {
         "code": "A.3.1",
         "t": "3.1 Receiving of chilled harvested crocodiles",
         "na": false
        },
        {
         "code": "A.3.2",
         "t": "3.2 Scrubbing, washing and treatment with a PEO-approved anti-microbial",
         "na": false
        },
        {
         "code": "A.3.3",
         "t": "3.3 Hanging on a rail to drip-dry before skinning; no floor contact; not within 2 m of a workstation",
         "na": false
        },
        {
         "code": "A.3.4",
         "t": "3.4 Holding chillers (or docked chiller truck)",
         "na": false
        }
       ]
      },
      {
       "h": "4 Does the inspector understand the procedures for:",
       "items": [
        {
         "code": "A.4.1",
         "t": "4.1 Verifying the health declaration per batch (date, owner/farm, number, herd health and mortality, medication and withdrawal)",
         "na": false
        },
        {
         "code": "A.4.2",
         "t": "4.2 Farm registration and traceability records",
         "na": false
        },
        {
         "code": "A.4.3",
         "t": "4.3 Confirming crocodiles were not fed condemned material from infectious or zoonotic animals",
         "na": false
        },
        {
         "code": "A.4.4",
         "t": "4.4 Handling and disposal of dead or rejected crocodiles as condemned",
         "na": false
        },
        {
         "code": "A.4.5",
         "t": "4.5 Communication with harvesting and slaughter personnel",
         "na": false
        },
        {
         "code": "A.4.6",
         "t": "4.6 Emergency slaughter, provisional slaughter and dirty crocodile SOPs",
         "na": false
        },
        {
         "code": "A.4.7",
         "t": "4.7 Issuing corrective actions",
         "na": false
        }
       ]
      },
      {
       "h": "5 Does the inspector have:",
       "items": [
        {
         "code": "A.5.1",
         "t": "5.1 A filing and record-keeping system",
         "na": false
        },
        {
         "code": "A.5.2",
         "t": "5.2 Current records of ante-mortem/harvesting inspections, health declarations and CARs issued",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "B1",
     "title": "Section B1: Post-mortem (primary) inspection, Crocodylus niloticus: things to consider",
     "max": 11,
     "na": false,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "B1.1",
         "t": "State of nutrition",
         "na": false
        },
        {
         "code": "B1.2",
         "t": "Colour",
         "na": false
        },
        {
         "code": "B1.3",
         "t": "Odour",
         "na": false
        },
        {
         "code": "B1.4",
         "t": "Symmetry",
         "na": false
        },
        {
         "code": "B1.5",
         "t": "Efficiency of bleeding",
         "na": false
        },
        {
         "code": "B1.6",
         "t": "Contamination",
         "na": false
        },
        {
         "code": "B1.7",
         "t": "Pathological conditions",
         "na": false
        },
        {
         "code": "B1.8",
         "t": "Parasitic infestation",
         "na": false
        },
        {
         "code": "B1.9",
         "t": "Injection marks",
         "na": false
        },
        {
         "code": "B1.10",
         "t": "Bruising and injuries",
         "na": false
        },
        {
         "code": "B1.11",
         "t": "Any abnormalities of muscles, bones, tendons, joints or other tissues",
         "na": false
        }
       ]
      }
     ],
     "control": [
      "Carcass (skin, head and feet removed): external surfaces O; muscle surfaces O, P, I*; exposed joint surfaces O; body cavities O; tail O, P (stays identifiable with the carcass until inspected)",
      "Head O (inspected, then handled as inedible / condemned)",
      "Viscera (correlated with the carcass; condemned after inspection): lungs O, P, I*; heart and pericardium O, I*; liver O, P, I*; spleen O, I*; kidneys O, P, I*; gastro-intestinal tract O; abdominal fat bodies O; genital organs O"
     ]
    },
    {
     "id": "B2",
     "title": "Section B2: Does the inspector:",
     "max": 14,
     "na": false,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "B2.1",
         "t": "1 Use the two-knife system; knives sterilised at 82 °C or more",
         "na": false
        },
        {
         "code": "B2.2",
         "t": "2 Make sound judgement (pass, detain, condemn)",
         "na": false
        },
        {
         "code": "B2.3",
         "t": "3 Keep viscera, head and tail correlated with the carcass",
         "na": false
        },
        {
         "code": "B2.4",
         "t": "4 Ensure nothing removes evidence before inspection",
         "na": false
        },
        {
         "code": "B2.5",
         "t": "5 Verify hygienic skinning",
         "na": false
        },
        {
         "code": "B2.6",
         "t": "6 Condemn meat contaminated with intestinal contents",
         "na": false
        },
        {
         "code": "B2.7",
         "t": "7 Trim and condemn localised lesions",
         "na": false
        },
        {
         "code": "B2.8",
         "t": "8 Condemn the whole carcass for generalised or systemic conditions",
         "na": false
        },
        {
         "code": "B2.9",
         "t": "9 Detain carcasses needing secondary inspection by the vet",
         "na": false
        },
        {
         "code": "B2.10",
         "t": "10 Handle all internal organs (red and rough offal) as condemned material after inspection",
         "na": false
        },
        {
         "code": "B2.11",
         "t": "11 Take the health declaration into account",
         "na": false
        },
        {
         "code": "B2.12",
         "t": "12 Final washing only after inspection; no prohibited substances",
         "na": false
        },
        {
         "code": "B2.13",
         "t": "13 Keep accurate records of detained and condemned carcasses and parts",
         "na": false
        },
        {
         "code": "B2.14",
         "t": "14 Issue NCRs",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "C",
     "title": "Section C: Administration, hygiene control and documentation",
     "max": 25,
     "na": true,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "C.1",
         "t": "1 Registered with the PEO and carries proof",
         "na": true
        },
        {
         "code": "C.2",
         "t": "2 Protective clothing",
         "na": true
        },
        {
         "code": "C.3",
         "t": "3 Calibrated thermometer and light meter",
         "na": true
        },
        {
         "code": "C.4",
         "t": "4 Pre-operational inspections with records",
         "na": true
        },
        {
         "code": "C.5",
         "t": "5 Decisions on commencement of slaughter",
         "na": true
        },
        {
         "code": "C.6",
         "t": "6 Random steriliser (82 °C or more) and hand-wash water (40 °C or more) checks",
         "na": true
        },
        {
         "code": "C.7",
         "t": "7 Lighting (540 lux at inspection points, 220 lux work areas)",
         "na": true
        },
        {
         "code": "C.8",
         "t": "8 Dressing room air at 12 °C or less for pre-chilled carcasses",
         "na": true
        },
        {
         "code": "C.9",
         "t": "9 Carcass core temperature (4 °C or less before dispatch; -12 °C or less frozen)",
         "na": true
        },
        {
         "code": "C.10",
         "t": "10 Thermo-control records",
         "na": true
        },
        {
         "code": "C.11",
         "t": "11 Health marking (PASSED mark LT/HT, abattoir no., 60 mm or more, purple edible ink, both sides of back and tail)",
         "na": true
        },
        {
         "code": "C.12",
         "t": "12 Stamps and labels secure",
         "na": true
        },
        {
         "code": "C.13",
         "t": "13 Condemned material handling (marked containers, green ink, removal or storage at -2 °C or less)",
         "na": true
        },
        {
         "code": "C.14",
         "t": "14 Returned products",
         "na": true
        },
        {
         "code": "C.15",
         "t": "15 Carcasses/meat received from other sources",
         "na": true
        },
        {
         "code": "C.16",
         "t": "16 Hygiene Management System and HMPs",
         "na": true
        },
        {
         "code": "C.17",
         "t": "17 Microbiological results (incl. weekly Salmonella) and water",
         "na": true
        },
        {
         "code": "C.18",
         "t": "18 Residue monitoring and withdrawal periods",
         "na": true
        },
        {
         "code": "C.19",
         "t": "19 HAS / internal audits filed",
         "na": true
        },
        {
         "code": "C.20",
         "t": "20 Suspends slaughter when non-conformances warrant, in writing; informs the PEO",
         "na": true
        },
        {
         "code": "C.21",
         "t": "21 NCRs and follow-up",
         "na": true
        },
        {
         "code": "C.22",
         "t": "22 Monthly report to the PEO with slaughter statistics",
         "na": true
        },
        {
         "code": "C.23",
         "t": "23 Training and CPD records",
         "na": true
        },
        {
         "code": "C.24",
         "t": "24 Filing system; records kept 5 years",
         "na": true
        },
        {
         "code": "C.25",
         "t": "25 Export establishments only: export consignment checks",
         "na": true
        }
       ]
      }
     ]
    }
   ],
   "example": {
    "no": [
     "A.2.4",
     "A.4.6",
     "B2.1",
     "C.7",
     "C.9"
    ],
    "na": [
     "C.25"
    ]
   }
  }
 },
 {
  "code": "poul",
  "label": "Poultry meat examiner PME I / II (SOP-MSA-PM-B004-1 V1)",
  "species": "P",
  "grades": "PME",
  "order": 2,
  "form_no": "SOP-MSA-PM-B004-1 V1",
  "built": true,
  "total": 43,
  "content": {
   "title": "Poultry meat examiners' evaluation, PME I / PME II (periodic monitoring)",
   "header": "Abattoir name, date, name of inspector/examiner, designation (PME II / PME I), signature, abattoir type (high, low or rural throughput). Form SOP-MSA-PM-B004-1 (V1, effective 1 Oct 2026), received 2 Nov 2026.",
   "naNote": "",
   "bandNote": "The form's printed guide: below 80% remove from the line for retraining, 80-85% training under a qualified Meat Inspector/PME II, 86-90% verbal guidance, 91-95% coaching, 95% and above proficient. Its \"91-95\" and \"95 and above\" overlap at 95; the one shared band table is used (Louis, 3 Nov 2026).",
   "doc": [
    "SOP-MSA-PM-B004-1",
    "V1",
    "1 August 2026",
    "1 October 2026"
   ],
   "sections": [
    {
     "id": "A",
     "title": "Section A: Primary meat inspection (first and second inspection points)",
     "max": 28,
     "na": false,
     "groups": [
      {
       "h": "1 First inspection point (post-defeathering; before head and feet removal and pre-evisceration wash)",
       "items": [
        {
         "code": "A.1",
         "t": "Confirms inspection takes place at the correct first inspection point (just after defeathering, before head/feet removal and pre-evisceration wash)",
         "na": false
        },
        {
         "code": "A.2",
         "t": "Inspects the whole carcass including head and feet at the first inspection point",
         "na": false
        },
        {
         "code": "A.3",
         "t": "Gives special attention to nutrition, completeness of bleeding, trauma, disease, colour, odour, consistency, conformation and other abnormalities",
         "na": false
        },
        {
         "code": "A.4",
         "t": "Does NOT allow trimming at the first inspection point (only totally condemned carcasses leave the line; trimming is done at the recovery area after evisceration)",
         "na": false
        },
        {
         "code": "A.5",
         "t": "Totally condemns carcasses that came into contact with re-circulated, contaminated water used to convey feathers",
         "na": false
        },
        {
         "code": "A.6",
         "t": "Correctly handles carcasses that accidentally contact the floor, per the approved protocol",
         "na": false
        }
       ]
      },
      {
       "h": "2 Stunning and bleeding compliance (observed)",
       "items": [
        {
         "code": "A.7",
         "t": "Verifies throat slitting is done within 10 seconds of stunning with a sharp knife",
         "na": false
        },
        {
         "code": "A.8",
         "t": "Verifies the spinal cord is NOT severed during throat slitting and stays intact until the bird has transpired",
         "na": false
        },
        {
         "code": "A.9",
         "t": "Verifies the two-knife system",
         "na": false
        },
        {
         "code": "A.10",
         "t": "Verifies a minimum of 90 seconds bleeding time",
         "na": false
        },
        {
         "code": "A.11",
         "t": "Totally condemns birds that are not properly bled",
         "na": false
        }
       ]
      },
      {
       "h": "3 Second inspection point (post-evisceration; before intestines are separated)",
       "items": [
        {
         "code": "A.12",
         "t": "Confirms inspection is done at the correct second inspection point (after evisceration, before intestines are separated)",
         "na": false
        },
        {
         "code": "A.13",
         "t": "Verifies organs are correlated with the carcass of origin until final inspection is completed",
         "na": false
        },
        {
         "code": "A.14",
         "t": "Verifies that NO viscera or part thereof is removed from dressed poultry before inspection",
         "na": false
        },
        {
         "code": "A.15",
         "t": "Observes hock joints and skin surface on each carcass",
         "na": false
        },
        {
         "code": "A.16",
         "t": "Observes the back of each carcass",
         "na": false
        },
        {
         "code": "A.17",
         "t": "Observes wings, legs, thighs and breast",
         "na": false
        },
        {
         "code": "A.18",
         "t": "Inspects body cavity, air sacs, lungs, heart, liver, spleen, gizzard, intestines, cloaca and bursa by observation",
         "na": false
        },
        {
         "code": "A.19",
         "t": "Correctly removes affected carcasses from the line for further inspection",
         "na": false
        },
        {
         "code": "A.20",
         "t": "Correctly passes, partially passes or condemns carcasses, organs and meat based on findings",
         "na": false
        }
       ]
      },
      {
       "h": "4 Inspection technique and judgement",
       "items": [
        {
         "code": "A.21",
         "t": "Uses correct organoleptic techniques (observation, palpation and incision where necessary)",
         "na": false
        },
        {
         "code": "A.22",
         "t": "Makes sound judgements on carcass and offal fitness for human consumption",
         "na": false
        },
        {
         "code": "A.23",
         "t": "Correctly identifies and records pathological conditions (e.g. cellulitis, airsacculitis, ascites, tumours, fractures, bruising, septicaemia)",
         "na": false
        },
        {
         "code": "A.24",
         "t": "Uses the two-knife/sterilizer system appropriately",
         "na": false
        },
        {
         "code": "A.25",
         "t": "Does proper trimming on contaminated, pathological or injured portions",
         "na": false
        },
        {
         "code": "A.26",
         "t": "Detains carcasses/organs requiring secondary (veterinary) inspection correctly",
         "na": false
        },
        {
         "code": "A.27",
         "t": "Has accurate records for condemned carcasses, organs and portions",
         "na": false
        },
        {
         "code": "A.28",
         "t": "Issues NCRs/CARs when deviations are identified",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "B",
     "title": "Section B: Handling of condemned material",
     "max": 5,
     "na": false,
     "groups": [
      {
       "h": "5 Condemned material handling",
       "items": [
        {
         "code": "B.1",
         "t": "Condemned material is placed in clearly marked, theft-proof \"CONDEMNED\" containers",
         "na": false
        },
        {
         "code": "B.2",
         "t": "Condemned material is kept in a holding area/dedicated chiller until safe disposal at end of the working day",
         "na": false
        },
        {
         "code": "B.3",
         "t": "Safe disposal of condemned material is monitored, per approved procedures",
         "na": false
        },
        {
         "code": "B.4",
         "t": "No condemned carcass or part is allowed into areas with edible products",
         "na": false
        },
        {
         "code": "B.5",
         "t": "Has records of daily birds slaughtered and number/weight of condemned carcasses and portions",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "C",
     "title": "Section C: Dispatch monitoring",
     "max": 6,
     "na": false,
     "groups": [
      {
       "h": "6 Dispatch and chilling monitoring",
       "items": [
        {
         "code": "C.1",
         "t": "Monitors that all carcasses are chilled to 10°C or below before wrapping, packing, portioning or cutting",
         "na": false
        },
        {
         "code": "C.2",
         "t": "Monitors that chilled meat is dispatched at 4°C or below",
         "na": false
        },
        {
         "code": "C.3",
         "t": "Monitors that frozen meat reaches a core temperature of -12°C or below before dispatch",
         "na": false
        },
        {
         "code": "C.4",
         "t": "Verifies dispatch: approves products at the point of dispatch after assessing slaughter, meat examination and hygiene management",
         "na": false
        },
        {
         "code": "C.5",
         "t": "Monitors handling and loading for transport (no rough offal mixed with red offal/carcasses unless in compliant sealed containers)",
         "na": false
        },
        {
         "code": "C.6",
         "t": "Verifies thermo-control records (dispatch, chillers, freezers)",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "D",
     "title": "Section D: Administration, hygiene management and compliance",
     "max": 4,
     "na": false,
     "groups": [
      {
       "h": "7 Registration and compliance",
       "items": [
        {
         "code": "D.1",
         "t": "Is registered with the PEO to conduct meat inspection at this specific abattoir",
         "na": false
        },
        {
         "code": "D.2",
         "t": "Wears correct protective clothing (safety hat, hair net, beard net, head and shoulder cape, white gumboots, waterproof apron) at all times",
         "na": false
        },
        {
         "code": "D.3",
         "t": "Maintains personal hygiene (showers before duty, washes hands and forearms frequently)",
         "na": false
        },
        {
         "code": "D.4",
         "t": "Refrains from jewellery, long or varnished nails and other prohibited conduct in meat handling areas",
         "na": false
        }
       ]
      }
     ]
    }
   ],
   "example": {
    "no": [
     "A.9",
     "A.20",
     "C.4"
    ],
    "na": []
   }
  }
 },
 {
  "code": "ost",
  "label": "Ostrich meat examiner (SOP-MSA-RM-B004 V5 as printed)",
  "species": "O",
  "grades": "ME",
  "order": 3,
  "form_no": "SOP-MSA-RM-B004 V5 (as printed on the ostrich form; to confirm)",
  "built": true,
  "total": 47,
  "content": {
   "title": "Ostrich meat examiners' evaluation (periodic monitoring)",
   "header": "Abattoir name, date, name of inspector, designation (printed \"Meat Inspector\" on this examiner form), signature.",
   "naNote": "Marks with a * (only if used for human consumption, or incision only if necessary) may be N/A and are then left out of the total, as in McAuley's app (to confirm).",
   "bandNote": "The form's printed bands: <80% retraining, 81-85% training, 86-90% verbal guidance, 91-95% coaching, >95% proficient. Platform uses the one shared band table.",
   "doc": [
    "SOP-MSA-RM-B004 (as printed on the ostrich form; to confirm)",
    "V5",
    "1 December 2024",
    "1 January 2025"
   ],
   "sections": [
    {
     "id": "A1",
     "title": "Section A: Primary meat inspection (ostriches): things to consider",
     "max": 12,
     "na": false,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "A1.1",
         "t": "State of nutrition",
         "na": false
        },
        {
         "code": "A1.2",
         "t": "Colour",
         "na": false
        },
        {
         "code": "A1.3",
         "t": "Odour",
         "na": false
        },
        {
         "code": "A1.4",
         "t": "Symmetry",
         "na": false
        },
        {
         "code": "A1.5",
         "t": "Efficiency of bleeding",
         "na": false
        },
        {
         "code": "A1.6",
         "t": "Contamination",
         "na": false
        },
        {
         "code": "A1.7",
         "t": "Pathological conditions",
         "na": false
        },
        {
         "code": "A1.8",
         "t": "Parasitic infestation",
         "na": false
        },
        {
         "code": "A1.9",
         "t": "Injection marks",
         "na": false
        },
        {
         "code": "A1.10",
         "t": "Age and sex",
         "na": false
        },
        {
         "code": "A1.11",
         "t": "Bruising and injuries",
         "na": false
        },
        {
         "code": "A1.12",
         "t": "Any abnormalities",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "CL",
     "title": "Section A: Control list for primary meat inspection (23 marks)",
     "max": 23,
     "na": false,
     "groups": [
      {
       "h": "Carcass",
       "items": [
        {
         "code": "CL.1",
         "t": "Lungs: I",
         "na": false
        },
        {
         "code": "CL.2",
         "t": "Air sacs (outside and inside): O",
         "na": false
        },
        {
         "code": "CL.3",
         "t": "Air sacs (outside and inside): I",
         "na": false
        },
        {
         "code": "CL.4",
         "t": "Trachea: O",
         "na": false
        },
        {
         "code": "CL.5",
         "t": "Oesophagus: O",
         "na": false
        },
        {
         "code": "CL.6",
         "t": "Pericardium: O",
         "na": false
        },
        {
         "code": "CL.7",
         "t": "Heart: O",
         "na": false
        },
        {
         "code": "CL.8",
         "t": "Heart: I",
         "na": false
        },
        {
         "code": "CL.9",
         "t": "Liver: O",
         "na": false
        },
        {
         "code": "CL.10",
         "t": "Liver: P",
         "na": false
        },
        {
         "code": "CL.11",
         "t": "Liver: I",
         "na": false
        },
        {
         "code": "CL.12",
         "t": "Gastro-intestinal tract: O",
         "na": false
        },
        {
         "code": "CL.13",
         "t": "Spleen: O",
         "na": false
        },
        {
         "code": "CL.14",
         "t": "Spleen: I* (if necessary)",
         "na": true
        },
        {
         "code": "CL.15",
         "t": "Kidneys: O",
         "na": false
        },
        {
         "code": "CL.16",
         "t": "Kidneys: I",
         "na": false
        },
        {
         "code": "CL.17",
         "t": "Peritoneum: O",
         "na": false
        },
        {
         "code": "CL.18",
         "t": "Genital organs: O",
         "na": false
        },
        {
         "code": "CL.19",
         "t": "Exposed joint surfaces: O",
         "na": false
        },
        {
         "code": "CL.20",
         "t": "Muscle surfaces: O",
         "na": false
        }
       ]
      },
      {
       "h": "Heads",
       "items": [
        {
         "code": "CL.21",
         "t": "Heads: O* (only if used for human consumption)",
         "na": true
        }
       ]
      },
      {
       "h": "Feet and wingtips",
       "items": [
        {
         "code": "CL.22",
         "t": "Feet: O* (only if used for human consumption)",
         "na": true
        },
        {
         "code": "CL.23",
         "t": "Wingtips: O* (only if used for human consumption)",
         "na": true
        }
       ]
      }
     ]
    },
    {
     "id": "A2",
     "title": "Section A (continued): Does the inspector:",
     "max": 8,
     "na": false,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "A2.1",
         "t": "Use the two-knife system",
         "na": false
        },
        {
         "code": "A2.2",
         "t": "Make sound judgement",
         "na": false
        },
        {
         "code": "A2.3",
         "t": "Understand the measle protocol",
         "na": false
        },
        {
         "code": "A2.4",
         "t": "Do proper trimming on pathology, scalding etc.",
         "na": false
        },
        {
         "code": "A2.5",
         "t": "Detain carcasses/organs requiring secondary inspection",
         "na": false
        },
        {
         "code": "A2.6",
         "t": "Have records for DFI and conditionally passed carcasses/organs",
         "na": false
        },
        {
         "code": "A2.7",
         "t": "Have accurate records for condemned organs",
         "na": false
        },
        {
         "code": "A2.8",
         "t": "Issue NCRs when required",
         "na": false
        }
       ]
      }
     ]
    },
    {
     "id": "B",
     "title": "Section B: Administration / documentation",
     "max": 4,
     "na": false,
     "groups": [
      {
       "h": "",
       "items": [
        {
         "code": "B.1",
         "t": "Is registered",
         "na": false
        },
        {
         "code": "B.2",
         "t": "Proper protective clothing",
         "na": false
        },
        {
         "code": "B.3",
         "t": "Can prepare a monthly Schedule 8/9 for submission to the relevant authorities",
         "na": false
        },
        {
         "code": "B.4",
         "t": "Has current training records",
         "na": false
        }
       ]
      }
     ]
    }
   ],
   "example": {
    "no": [
     "A1.10",
     "A2.3"
    ],
    "na": [
     "CL.21"
    ]
   }
  }
 },
 {
  "code": "rm",
  "label": "Red meat inspector (SOP-MSA-RM-B004 V5)",
  "species": "R",
  "grades": "MI,ME",
  "order": 4,
  "form_no": "SOP-MSA-RM-B004 V5",
  "built": false,
  "total": 104,
  "content": {
   "title": "SOP-MSA-RM-B004 (V5): 104 points",
   "doc": [
    "SOP-MSA-RM-B004",
    "V5",
    "",
    ""
   ],
   "note": "Received 2 Nov 2026; not built into the platform yet. The questions listed are the ones named in McAuley's app (8 Nov 2026), for the count of questions failed most often.",
   "known_questions": [
    {
     "code": "K1",
     "t": "Uses the two-knife/sterilizer system appropriately"
    },
    {
     "code": "K2",
     "t": "Has the ability to identify measle cysts on carcasses/organs"
    },
    {
     "code": "K3",
     "t": "Understands and applies the measle protocol"
    },
    {
     "code": "K4",
     "t": "Does random sterilizer temperature checks (82 °C or more)"
    },
    {
     "code": "K5",
     "t": "Verifies thermo-control records (dispatch, chillers, freezers)"
    },
    {
     "code": "K6",
     "t": "Issues NCRs on non-conformances"
    },
    {
     "code": "K7",
     "t": "Can prepare a monthly Schedule 8/9 for submission"
    },
    {
     "code": "K8",
     "t": "Safe offloading: inspects arriving animals and identifies welfare issues"
    }
   ]
  }
 },
 {
  "code": "pmi",
  "label": "Poultry meat inspector (SOP-MSA-PM-B004 V1)",
  "species": "P",
  "grades": "MI",
  "order": 5,
  "form_no": "SOP-MSA-PM-B004 V1",
  "built": false,
  "total": 98,
  "content": {
   "title": "Poultry meat inspector form: 98 points",
   "doc": [
    "SOP-MSA-PM-B004",
    "V1",
    "",
    ""
   ],
   "note": "Received 2 Nov 2026; not built into the platform yet.",
   "known_questions": []
  }
 }
]''')


def _hash(content):
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def add(apps, schema_editor):
    EvalForm = apps.get_model("evaluations", "EvalForm")
    EvalFormVersion = apps.get_model("evaluations", "EvalFormVersion")
    for f in FORMS:
        form, _ = EvalForm.objects.get_or_create(form_code=f["code"], defaults=dict(label=f["label"], species=f["species"],
                                                                                   grades=f["grades"], order_no=f["order"]))
        doc = f["content"]["doc"]
        EvalFormVersion.objects.get_or_create(form=form, version_no=1, defaults=dict(
            doc_no=doc[0], revision=doc[1], issued=doc[2], effective=doc[3], form_no=f["form_no"], built=f["built"], total=f["total"],
            content=f["content"], content_hash=_hash(f["content"]),
            source="Louis's office design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026), from McAuley's forms and app"))


def remove(apps, schema_editor):
    apps.get_model("evaluations", "EvalFormVersion").objects.filter(version_no=1).delete()
    apps.get_model("evaluations", "EvalForm").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("evaluations", "0002_history_rules")]
    operations = [migrations.RunPython(add, remove)]
