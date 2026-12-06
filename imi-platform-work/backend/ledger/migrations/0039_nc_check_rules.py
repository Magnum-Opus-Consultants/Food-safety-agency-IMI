"""Batch A part 1, item A7 (design addendum 11 v2.5, 2.3 step 5; D3; P1-4; N6d; R5-D1) in the database. Older migrations are never edited.

`ledger_nccheck`: of the CAR's OWN record (IMI30); typed only by a person who holds 'sync.morning' there AND has a login (IMI31, the
same guard as a reply: `imi_guard_nc_follow_up`, ledger/0035); 'not effective' always carries a new due date (CHECK, ledger/0038);
a re-check reading is tied to its limit exactly as a reading is (R1); round 1 or more. Never refused for its round or for arriving
late (flags). Server time. Append-only and chained. Reversible ONLY for the A1 upgrade test (rolled-back transaction).
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_nccheck
  ADD CONSTRAINT nc_check_round CHECK (round_no >= 1),
  ADD CONSTRAINT nc_check_recheck_r1 CHECK (recheck_value IS NULL OR (recheck_limit IS NOT NULL AND (
        (recheck_direction = 'max' AND ((recheck_value <= recheck_limit) = (recheck_result = 'ok')))
     OR (recheck_direction = 'min' AND ((recheck_value >= recheck_limit) = (recheck_result = 'ok'))))));
CREATE TRIGGER guard_nc_check BEFORE INSERT ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_follow_up();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_nccheck FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_check', 'ledger_nccheck', 'check_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_check', 'check_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_nccheck;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_check';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_nccheck;
DROP TRIGGER IF EXISTS no_change ON ledger_nccheck;
DROP TRIGGER IF EXISTS guard_nc_check ON ledger_nccheck;
ALTER TABLE ledger_nccheck DROP CONSTRAINT IF EXISTS nc_check_recheck_r1, DROP CONSTRAINT IF EXISTS nc_check_round;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0038_nc_check")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
