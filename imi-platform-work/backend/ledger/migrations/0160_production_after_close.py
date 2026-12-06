"""Production build (spec "Production build spec (29 Nov 2026)"): nothing is added to Production after the day is closed. Older migrations
are never edited: imi_guard_entry is replaced here, forward only.

The record's close (ledger_morningclose, what the phone's "Submit and close the day" sends) now also refuses a PRODUCTION entry
(IMI13, record_closed), the same rule the program applies in ledger/production.py. The order is the program's: the Production lock
first (IMI12, R13: imi_lock_verdict, ledger/0022 and 0023, unchanged), then the closed day. The Morning rule of 0009/0022 is kept word
for word (a closed Morning takes an answer only through an approved correction). The vet's lines (ledger_vetdecision,
ledger_vetconfirmation) are other tables and are not touched (R30: they always flow in). Reversible: the reverse puts back the 0022
function exactly."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  IF NEW.part = 'production' THEN
    IF imi_lock_verdict(NEW.record_id) = 'not' THEN
      RAISE EXCEPTION 'Production capture refused: slaughter may NOT commence' USING ERRCODE = 'IMI12';
    END IF;
    IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
      RAISE EXCEPTION 'Production capture refused: the day is closed' USING ERRCODE = 'IMI13';
    END IF;
  END IF;
  IF NEW.part = 'morning' THEN
    IF NEW.via_correction_id IS NULL THEN
      IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
        RAISE EXCEPTION 'Morning is closed: use a correction request' USING ERRCODE = 'IMI13';
      END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM ledger_correctionrequest q JOIN ledger_correctionoutcome o ON o.request_id = q.request_id
                       WHERE q.request_id = NEW.via_correction_id AND o.outcome = 'approved' AND q.record_id = NEW.record_id
                         AND q.item_key = NEW.item_key AND q.slot = NEW.slot) THEN
      RAISE EXCEPTION 'an entry via a correction needs an approved correction for this item' USING ERRCODE = 'IMI13';
    END IF;
  END IF;
  RETURN NEW;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  IF NEW.part = 'production' THEN
    IF imi_lock_verdict(NEW.record_id) = 'not' THEN
      RAISE EXCEPTION 'Production capture refused: slaughter may NOT commence' USING ERRCODE = 'IMI12';
    END IF;
  END IF;
  IF NEW.part = 'morning' THEN
    IF NEW.via_correction_id IS NULL THEN
      IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
        RAISE EXCEPTION 'Morning is closed: use a correction request' USING ERRCODE = 'IMI13';
      END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM ledger_correctionrequest q JOIN ledger_correctionoutcome o ON o.request_id = q.request_id
                       WHERE q.request_id = NEW.via_correction_id AND o.outcome = 'approved' AND q.record_id = NEW.record_id
                         AND q.item_key = NEW.item_key AND q.slot = NEW.slot) THEN
      RAISE EXCEPTION 'an entry via a correction needs an approved correction for this item' USING ERRCODE = 'IMI13';
    END IF;
  END IF;
  RETURN NEW;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0150_correction_window_72_hours")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
