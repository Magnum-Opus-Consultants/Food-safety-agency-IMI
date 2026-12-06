"""Louis's office design: what a person adds is never changed or removed by anybody afterwards.

- Your input: a note and its files are written once (the page only adds; the design has no change or delete). UPDATE, DELETE and
  TRUNCATE are refused by the database (imi_refuse_change, formdefs/0002).
- The history of the texts head office keeps up to date (Compliance, Report layouts) and of the Questions is append-only, as the
  design's history rule (decision sheet item 13, Louis 10 Nov 2026): "FSA's server writes each line when the action happens; no user
  can change or delete it."
The texts and the questions themselves are changed in place (with who and when on the row) and are never deleted either.
Older migrations are never edited.
"""
from django.db import migrations

APPEND_ONLY = ["officecontent_note", "officecontent_notefile", "officecontent_contentblockhistory", "officecontent_questionhistory"]
NEVER_DELETED = ["officecontent_contentblock", "officecontent_question"]

SQL = "\n".join(
    [f"CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();\n"
     f"CREATE TRIGGER no_truncate BEFORE TRUNCATE ON {t} FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();" for t in APPEND_ONLY]
    + [f"CREATE TRIGGER no_delete BEFORE DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();\n"
       f"CREATE TRIGGER no_truncate BEFORE TRUNCATE ON {t} FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();" for t in NEVER_DELETED])

REVERSE = "\n".join(
    [f"DROP TRIGGER IF EXISTS no_change ON {t}; DROP TRIGGER IF EXISTS no_truncate ON {t};" for t in APPEND_ONLY]
    + [f"DROP TRIGGER IF EXISTS no_delete ON {t}; DROP TRIGGER IF EXISTS no_truncate ON {t};" for t in NEVER_DELETED])


class Migration(migrations.Migration):
    dependencies = [("officecontent", "0001_initial"), ("formdefs", "0002_freeze_published")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
