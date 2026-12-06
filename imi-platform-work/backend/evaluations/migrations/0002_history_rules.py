"""The history of an evaluation is written by the server and never changed or deleted (the design's HIST_SERVER: "FSA's server writes
each line when the action happens; no user can change or delete it. Kept 5 years with the record.").

The database refuses UPDATE and DELETE on evaluations_evaluationevent, and DELETE on evaluations_evaluation (an evaluation is never
removed; a draft is cleared, not deleted). TRUNCATE is left to the test runner's flush. Older migrations are never edited.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_evaluation_history_refuse() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'the evaluation history is never changed or deleted (%)', TG_OP USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER evaluation_event_no_update BEFORE UPDATE OR DELETE ON evaluations_evaluationevent
  FOR EACH ROW EXECUTE FUNCTION imi_evaluation_history_refuse();
CREATE TRIGGER evaluation_no_delete BEFORE DELETE ON evaluations_evaluation
  FOR EACH ROW EXECUTE FUNCTION imi_evaluation_history_refuse();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS evaluation_no_delete ON evaluations_evaluation;
DROP TRIGGER IF EXISTS evaluation_event_no_update ON evaluations_evaluationevent;
DROP FUNCTION IF EXISTS imi_evaluation_history_refuse();
"""


class Migration(migrations.Migration):
    dependencies = [("evaluations", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
