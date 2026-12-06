"""Real sign-in S2 (design 19 Nov 2026, 2.9): the account history is written BY THE DATABASE, append-only, with its own hash chain.

- imi_write_account_event(subject, kind, detail): the one writer. It reads who and why from the transaction's settings imi.actor (a
  person id), imi.operator (a typed name, for a command run on the server) and imi.reason (people.history.account_change sets them).
  With none of them it writes "no actor given: changed outside the program", for a person to look at.
- Triggers write a line for: a person made or changed (switched off or on, login allowed or removed, renamed, login name changed, kind
  changed); a role given, changed or ended; a phone registered, cancelled or changed; a password changed and Django's own on/off switch
  changed alone (auth_user). The set-up codes add theirs in people/0115.
- People, assignments and phones are never deleted (DELETE and TRUNCATE refused): a role is ended (valid_to), a person switched off,
  a phone cancelled. Updates are NOT refused (existing tests move an assignment on purpose); every update is recorded before and after.
- Never written into a line: a password or its hash, a code, a pass, a full ID number (imi_mask_login keeps the last 4 characters).
- Tamper-EVIDENCE, not tamper-proof (as ledger 0002): the table owner can switch triggers off; imi_verify_account_chain() then finds the
  changed or missing line. That holds only if the program's database account cannot switch triggers off (design 2.9; the server's set-up).
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_mask_login(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN t ~ '[0-9]{6,}' THEN '...' || right(t, 4) ELSE t END $$;

CREATE FUNCTION imi_account_genesis() RETURNS bytea LANGUAGE sql IMMUTABLE AS $$
  SELECT sha256(convert_to('IMI-account-history-genesis', 'UTF8')) $$;

CREATE FUNCTION imi_account_content_hash(e people_accountevent) RETURNS bytea LANGUAGE sql IMMUTABLE AS $$
  SELECT sha256(convert_to(concat_ws('|', e.event_no::text,
                                     to_char(e.at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
                                     coalesce(e.actor_id::text, '-'), e.actor_note, coalesce(e.subject_id::text, '-'),
                                     e.kind, e.detail::text, e.reason), 'UTF8')) $$;

CREATE FUNCTION imi_write_account_event(subject uuid, kind text, detail jsonb) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e people_accountevent; actor text; note text; prev bytea;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('imi-account-history', 0));
  actor := nullif(current_setting('imi.actor', true), '');
  note := coalesce(nullif(current_setting('imi.operator', true), ''), '');
  IF actor IS NULL AND note = '' THEN note := 'no actor given: changed outside the program'; END IF;
  SELECT a.event_no, a.row_hash INTO e.event_no, prev FROM people_accountevent a ORDER BY a.event_no DESC LIMIT 1;
  e.event_no := coalesce(e.event_no, 0) + 1;
  prev := coalesce(prev, imi_account_genesis());
  e.at := date_trunc('microseconds', clock_timestamp());
  e.actor_id := actor::uuid;
  e.actor_note := note;
  e.subject_id := subject;
  e.kind := kind;
  e.detail := coalesce(detail, '{}'::jsonb);
  e.reason := coalesce(current_setting('imi.reason', true), '');
  e.prev_hash := prev;
  e.row_hash := sha256(prev || imi_account_content_hash(e));
  INSERT INTO people_accountevent (event_no, at, actor_id, actor_note, subject_id, kind, detail, reason, prev_hash, row_hash)
  VALUES (e.event_no, e.at, e.actor_id, e.actor_note, e.subject_id, e.kind, e.detail, e.reason, e.prev_hash, e.row_hash);
END $$;

CREATE FUNCTION imi_verify_account_chain() RETURNS TABLE (bad_event bigint, problem text) LANGUAGE plpgsql AS $$
DECLARE e people_accountevent; expect bigint := 1; prev bytea := imi_account_genesis();
BEGIN
  FOR e IN SELECT * FROM people_accountevent ORDER BY event_no LOOP
    IF e.event_no <> expect THEN bad_event := expect; problem := 'line missing'; RETURN NEXT; RETURN; END IF;
    IF e.prev_hash <> prev THEN bad_event := e.event_no; problem := 'chain broken (previous fingerprint differs)'; RETURN NEXT; RETURN; END IF;
    IF e.row_hash <> sha256(prev || imi_account_content_hash(e)) THEN bad_event := e.event_no; problem := 'content changed'; RETURN NEXT; RETURN; END IF;
    prev := e.row_hash;
    expect := expect + 1;
  END LOOP;
END $$;

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON people_accountevent FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_accountevent FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

-- people: never deleted; every insert and every change recorded.
CREATE FUNCTION imi_person_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    PERFORM imi_write_account_event(NEW.person_id, 'created', jsonb_build_object('login_hint', imi_mask_login(NEW.login_name),
            'display_name', NEW.display_name, 'is_invented', NEW.is_invented, 'has_login', NEW.has_login, 'active', NEW.active));
    RETURN NULL;
  END IF;
  IF NEW.active IS DISTINCT FROM OLD.active THEN
    PERFORM imi_write_account_event(NEW.person_id, CASE WHEN NEW.active THEN 'switched_on' ELSE 'switched_off' END, '{}'::jsonb);
  END IF;
  IF NEW.has_login IS DISTINCT FROM OLD.has_login THEN
    PERFORM imi_write_account_event(NEW.person_id, CASE WHEN NEW.has_login THEN 'login_allowed' ELSE 'login_removed' END, '{}'::jsonb);
  END IF;
  IF NEW.display_name IS DISTINCT FROM OLD.display_name THEN
    PERFORM imi_write_account_event(NEW.person_id, 'renamed', jsonb_build_object('from', OLD.display_name, 'to', NEW.display_name));
  END IF;
  IF NEW.login_name IS DISTINCT FROM OLD.login_name THEN
    PERFORM imi_write_account_event(NEW.person_id, 'login_name_changed',
            jsonb_build_object('from_hint', imi_mask_login(OLD.login_name), 'to_hint', imi_mask_login(NEW.login_name)));
  END IF;
  IF NEW.is_invented IS DISTINCT FROM OLD.is_invented THEN
    PERFORM imi_write_account_event(NEW.person_id, 'kind_changed', jsonb_build_object('is_invented', NEW.is_invented));
  END IF;
  IF NEW.user_id IS DISTINCT FROM OLD.user_id THEN
    PERFORM imi_write_account_event(NEW.person_id, 'login_account_changed', '{}'::jsonb);
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER history AFTER INSERT OR UPDATE ON people_person FOR EACH ROW EXECUTE FUNCTION imi_person_history();
CREATE TRIGGER no_delete BEFORE DELETE ON people_person FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_person FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

-- assignments (roles): never deleted, ended by valid_to; every insert and change recorded with what it was and what it is.
CREATE FUNCTION imi_assignment_history() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE now_ jsonb; was jsonb;
BEGIN
  now_ := jsonb_build_object('assignment_id', NEW.id, 'role', NEW.role_id, 'scope_type', NEW.scope_type, 'scope_value', NEW.scope_value,
                             'valid_from', NEW.valid_from, 'valid_to', NEW.valid_to);
  IF TG_OP = 'INSERT' THEN
    PERFORM imi_write_account_event(NEW.person_id, 'role_given', now_);
    RETURN NULL;
  END IF;
  was := jsonb_build_object('assignment_id', OLD.id, 'role', OLD.role_id, 'scope_type', OLD.scope_type, 'scope_value', OLD.scope_value,
                            'valid_from', OLD.valid_from, 'valid_to', OLD.valid_to);
  IF was = now_ AND NEW.person_id = OLD.person_id THEN RETURN NULL; END IF;
  IF NEW.person_id = OLD.person_id AND (was - 'valid_to') = (now_ - 'valid_to') AND NEW.valid_to IS NOT NULL THEN
    PERFORM imi_write_account_event(NEW.person_id, 'role_ended', now_ || jsonb_build_object('was_valid_to', OLD.valid_to));
  ELSE
    PERFORM imi_write_account_event(NEW.person_id, 'role_changed', jsonb_build_object('was', was, 'now', now_, 'was_person', OLD.person_id));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER history AFTER INSERT OR UPDATE ON people_assignment FOR EACH ROW EXECUTE FUNCTION imi_assignment_history();
CREATE TRIGGER no_delete BEFORE DELETE ON people_assignment FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_assignment FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

-- phones: never deleted; registered, cancelled or changed is recorded (never the pass or its fingerprint).
CREATE FUNCTION imi_device_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    PERFORM imi_write_account_event(NEW.person_id, 'device_registered', jsonb_build_object('device_id', NEW.device_id, 'label', NEW.label));
    RETURN NULL;
  END IF;
  IF NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
    PERFORM imi_write_account_event(NEW.person_id, CASE WHEN NEW.revoked_at IS NULL THEN 'device_uncancelled' ELSE 'device_cancelled' END,
            jsonb_build_object('device_id', NEW.device_id, 'label', NEW.label));
  END IF;
  IF NEW.person_id IS DISTINCT FROM OLD.person_id OR NEW.token_hash IS DISTINCT FROM OLD.token_hash THEN
    PERFORM imi_write_account_event(NEW.person_id, 'device_changed', jsonb_build_object('device_id', NEW.device_id, 'was_person', OLD.person_id));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER history AFTER INSERT OR UPDATE ON people_device FOR EACH ROW EXECUTE FUNCTION imi_device_history();
CREATE TRIGGER no_delete BEFORE DELETE ON people_device FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_device FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

-- Django's own login row: a password change (never the hash), and its on/off switch when it moves out of step with the person's.
CREATE FUNCTION imi_user_history() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE pid uuid; pactive boolean;
BEGIN
  SELECT p.person_id, p.active INTO pid, pactive FROM people_person p WHERE p.user_id = NEW.id;
  IF NEW.password IS DISTINCT FROM OLD.password THEN
    PERFORM imi_write_account_event(pid, CASE WHEN NEW.password LIKE '!%' THEN 'password_made_unusable' ELSE 'password_changed' END,
            CASE WHEN pid IS NULL THEN jsonb_build_object('user_id', NEW.id) ELSE '{}'::jsonb END);
  END IF;
  IF NEW.is_active IS DISTINCT FROM OLD.is_active AND (pid IS NULL OR NEW.is_active IS DISTINCT FROM pactive) THEN
    PERFORM imi_write_account_event(pid, CASE WHEN NEW.is_active THEN 'login_switched_on_alone' ELSE 'login_switched_off_alone' END,
            CASE WHEN pid IS NULL THEN jsonb_build_object('user_id', NEW.id) ELSE '{}'::jsonb END);
  END IF;
  IF NEW.username IS DISTINCT FROM OLD.username THEN
    PERFORM imi_write_account_event(pid, 'login_name_changed', jsonb_build_object('from_hint', imi_mask_login(OLD.username),
            'to_hint', imi_mask_login(NEW.username), 'where', 'auth_user'));
  END IF;
  IF NEW.is_superuser IS DISTINCT FROM OLD.is_superuser OR NEW.is_staff IS DISTINCT FROM OLD.is_staff THEN
    PERFORM imi_write_account_event(pid, 'django_rights_changed', jsonb_build_object('is_superuser', NEW.is_superuser, 'is_staff', NEW.is_staff));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER imi_history AFTER UPDATE ON auth_user FOR EACH ROW EXECUTE FUNCTION imi_user_history();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS imi_history ON auth_user;
DROP FUNCTION IF EXISTS imi_user_history();
DROP TRIGGER IF EXISTS history ON people_device; DROP TRIGGER IF EXISTS no_delete ON people_device; DROP TRIGGER IF EXISTS no_truncate ON people_device;
DROP FUNCTION IF EXISTS imi_device_history();
DROP TRIGGER IF EXISTS history ON people_assignment; DROP TRIGGER IF EXISTS no_delete ON people_assignment;
DROP TRIGGER IF EXISTS no_truncate ON people_assignment;
DROP FUNCTION IF EXISTS imi_assignment_history();
DROP TRIGGER IF EXISTS history ON people_person; DROP TRIGGER IF EXISTS no_delete ON people_person; DROP TRIGGER IF EXISTS no_truncate ON people_person;
DROP FUNCTION IF EXISTS imi_person_history();
DROP TRIGGER IF EXISTS no_change ON people_accountevent; DROP TRIGGER IF EXISTS no_truncate ON people_accountevent;
DROP FUNCTION IF EXISTS imi_verify_account_chain();
DROP FUNCTION IF EXISTS imi_write_account_event(uuid, text, jsonb);
DROP FUNCTION IF EXISTS imi_account_content_hash(people_accountevent);
DROP FUNCTION IF EXISTS imi_account_genesis();
DROP FUNCTION IF EXISTS imi_mask_login(text);
"""


class Migration(migrations.Migration):
    dependencies = [("people", "0113_account_event"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
