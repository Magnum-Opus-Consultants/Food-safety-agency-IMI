"""Batch A part 1, item A2 (design addendum 11 v2.5, section 2.2.1; P1-2, N6a, N6b, C1) in the database. Older migrations are never edited.

The CAR number `YYMMDD-PPPPPP-AA-NNN` (NNN becomes 4 digits after 999; at most 21 characters):
- YYMMDD = the day RECORD's date (never the phone clock); PPPPPP = the abattoir's CAR prefix; AA = the area code at raise.
- `imi_car_prefix(ab)`: the abattoir's prefix, made at its first raise when missing ('A' + 5 digits from a sequence, so a prefix is
  never re-used), under a lock on the abattoir. Never a refusal.
- `imi_car_number(ab, d, area)`: under the advisory lock on abattoir + date ('car:<abattoir>:<date>'), the next number of the counter
  for that abattoir and date, across all shifts and areas. A number already taken (a clash) is skipped: the next one is taken. A raise
  is never refused because of its number (R-N2).
- The system-wide uniqueness rule on `nc_detail.car_ref` (C1: added with the new numbering, not in A1).
- A prefix never changes and is never deleted; a counter is never deleted (only the function moves it on).
- Reversible ONLY so the A1 upgrade test can step back to ledger 0027 inside its rolled-back test transaction.
Lock order (brief 12 rule 9): the sync program takes the abattoir + date lock BEFORE the record's lock for an nc.raise (ledger/sync.py).
"""
from django.db import migrations

SQL = r"""
CREATE SEQUENCE imi_car_prefix_seq START 1;

CREATE FUNCTION imi_car_prefix(ab uuid) RETURNS text LANGUAGE plpgsql AS $$
DECLARE p text;
BEGIN
  SELECT prefix INTO p FROM ledger_carprefix WHERE abattoir_id = ab;
  IF p IS NOT NULL THEN RETURN p; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('car-prefix:' || ab::text, 0));
  SELECT prefix INTO p FROM ledger_carprefix WHERE abattoir_id = ab;
  IF p IS NOT NULL THEN RETURN p; END IF;
  LOOP
    p := 'A' || lpad(nextval('imi_car_prefix_seq')::text, 5, '0');
    EXIT WHEN NOT EXISTS (SELECT 1 FROM ledger_carprefix WHERE prefix = p);
  END LOOP;
  INSERT INTO ledger_carprefix (abattoir_id, prefix, made_at) VALUES (ab, p, now());
  RETURN p;
END $$;

CREATE FUNCTION imi_car_number(ab uuid, d date, area text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE p text; n int; num text;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('car:' || ab::text || ':' || d::text, 0));
  p := imi_car_prefix(ab);
  LOOP
    INSERT INTO ledger_carcounter (abattoir_id, record_date, last_no) VALUES (ab, d, 1)
      ON CONFLICT (abattoir_id, record_date) DO UPDATE SET last_no = ledger_carcounter.last_no + 1
      RETURNING last_no INTO n;
    num := to_char(d, 'YYMMDD') || '-' || p || '-' || area || '-' || CASE WHEN n < 1000 THEN lpad(n::text, 3, '0') ELSE n::text END;
    EXIT WHEN NOT EXISTS (SELECT 1 FROM ledger_ncdetail WHERE car_ref = num)
          AND NOT EXISTS (SELECT 1 FROM ledger_nonconformance WHERE car_number = num);
  END LOOP;
  RETURN num;
END $$;

CREATE UNIQUE INDEX nc_detail_car_ref_unique ON ledger_ncdetail (car_ref);

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_carprefix FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_carprefix FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_delete BEFORE DELETE ON ledger_carcounter FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_carcounter FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS no_truncate ON ledger_carcounter;
DROP TRIGGER IF EXISTS no_delete ON ledger_carcounter;
DROP TRIGGER IF EXISTS no_truncate ON ledger_carprefix;
DROP TRIGGER IF EXISTS no_change ON ledger_carprefix;
DROP INDEX IF EXISTS nc_detail_car_ref_unique;
DROP FUNCTION IF EXISTS imi_car_number(uuid, date, text);
DROP FUNCTION IF EXISTS imi_car_prefix(uuid);
DROP SEQUENCE IF EXISTS imi_car_prefix_seq;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0030_car_prefix_and_counter")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
