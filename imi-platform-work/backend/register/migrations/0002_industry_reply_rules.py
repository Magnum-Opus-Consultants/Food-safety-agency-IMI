"""The abattoir's own answer to a CAR (Louis's office design: "Industry ... Can answer its own corrective actions"), held by the database
the same way the ledger holds the inspector's reply (ledger/0035). Older migrations are never edited.

`register_industryreply`:
- of the non-conformance's OWN record (IMI30, the ledger's code);
- typed only by a person who holds 'nc.industry_reply' for that abattoir AND has a login (IMI31, the ledger's code; register/0003 gives the
  permission to role 'industry' only, whose scope is its own abattoir);
- only on a CAR that is ISSUED and directed at the ABATTOIR (Louis's recipient types: a supplier's, a service provider's or an FSA staff
  member's CAR is never answered by the abattoir) (IMIR1), and not withdrawn or closed (IMIR2);
- root cause and corrective action written (CHECK); server time;
- append-only (no update, no delete, no truncate) and CHAINED: every row is a ledger line of the CAR's day (imi_chain_source grows, as
  every chained table of the ledger did), so imi_verify_chain covers it and names a row without a line.
Reversible only inside a rolled-back test transaction; never run backwards on a real database.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE register_industryreply
  ADD CONSTRAINT register_industry_reply_root_cause CHECK (length(btrim(root_cause)) > 0),
  ADD CONSTRAINT register_industry_reply_corrective_action CHECK (length(btrim(corrective_action)) > 0);

CREATE FUNCTION imi_guard_industry_reply() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid; rtype text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_nonconformance n WHERE n.nc_id = NEW.nc_id AND n.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'the abattoir''s answer needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(NEW.entered_by_id, 'nc.industry_reply', ab) THEN
    RAISE EXCEPTION 'only a signed-in industry user of this abattoir answers its CAR' USING ERRCODE = 'IMI31';
  END IF;
  SELECT recipient_type INTO rtype FROM ledger_ncissue WHERE nc_id = NEW.nc_id;
  IF rtype IS DISTINCT FROM 'abattoir' THEN
    RAISE EXCEPTION 'the abattoir answers only an issued CAR directed at the abattoir' USING ERRCODE = 'IMIR1';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id)
     OR EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome IN ('accepted', 'closed_no_reply')) THEN
    RAISE EXCEPTION 'the CAR is withdrawn or closed' USING ERRCODE = 'IMIR2';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_industry_reply BEFORE INSERT ON register_industryreply FOR EACH ROW EXECUTE FUNCTION imi_guard_industry_reply();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON register_industryreply FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON register_industryreply FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('industry_reply', 'register_industryreply', 'reply_id');
CREATE TRIGGER chain AFTER INSERT ON register_industryreply FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('industry_reply', 'reply_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON register_industryreply;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'industry_reply';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON register_industryreply;
DROP TRIGGER IF EXISTS no_change ON register_industryreply;
DROP TRIGGER IF EXISTS guard_industry_reply ON register_industryreply;
DROP FUNCTION IF EXISTS imi_guard_industry_reply();
ALTER TABLE register_industryreply DROP CONSTRAINT IF EXISTS register_industry_reply_corrective_action,
  DROP CONSTRAINT IF EXISTS register_industry_reply_root_cause;
"""


class Migration(migrations.Migration):
    dependencies = [("register", "0001_initial"), ("ledger", "0160_production_after_close")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
