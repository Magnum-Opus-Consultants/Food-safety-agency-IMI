"""The backup and restore drill (design 03, test suite 10). Run by hand:  python3 scripts/backup_drill.py

1. pg_dump of imi_dev into ~/imi-dev/backups/ (outside OneDrive and outside the repository; the file is KEPT).
2. A NEW scratch database (imi_drill_<time>) made by this drill, the dump restored into it (triggers held off while the
   rows are loaded, so the chain and alert makers do not run a second time).
3. The row count of every table compared, and imi_verify_chain() run on every day record of the copy.
4. One old ledger line changed by hand IN THE SCRATCH COPY ONLY; imi_verify_chain() must name it.
5. The scratch database is dropped by the drill itself (its own scratch; imi_dev is never written to).
Connects as the Mac's own user through the private socket folder ~/imi-dev/run (port 5434 only; never 5432).
Exit code 0 only if every check passed.
"""
import datetime
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
PGBIN = os.environ.get("IMI_PGBIN", f"{HOME}/Applications/Postgres.app/Contents/Versions/18/bin")
SOCK = f"{HOME}/imi-dev/run"
PORT = "5434"
SRC = "imi_dev"
OUT = f"{HOME}/imi-dev/backups"
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""), flush=True)
    if not cond:
        fails.append(name)


def run(*args, db=None, input_=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    cmd = [f"{PGBIN}/{args[0]}", "-h", SOCK, "-p", PORT, *args[1:]]
    if db:
        cmd += ["-d", db]
    return subprocess.run(cmd, env=env, capture_output=True, text=True, input=input_)


def sql(db, q):
    r = run("psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-c", q, db=db)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout.strip()


def tables(db):
    return sql(db, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1").split("\n")


def counts(db):
    return {t: int(sql(db, f'SELECT count(*) FROM "{t}"')) for t in tables(db)}


def main():
    assert PORT != "5432"
    os.makedirs(OUT, mode=0o700, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dump = f"{OUT}/imi_dev-{stamp}.dump"
    scratch = f"imi_drill_{stamp.replace('-', '_')}"
    t0 = time.monotonic()
    r = run("pg_dump", "-Fc", "-f", dump, db=SRC)
    check("pg_dump of imi_dev", r.returncode == 0 and os.path.getsize(dump) > 0, r.stderr[:200])
    os.chmod(dump, 0o600)
    print(f"     dump: {dump} ({os.path.getsize(dump)} bytes, kept)")
    before = counts(SRC)
    r = run("createdb", scratch)
    check(f"scratch database {scratch} made by the drill", r.returncode == 0, r.stderr[:200])
    try:
        r = run("pg_restore", "--no-owner", "--disable-triggers", "--exit-on-error", "-d", scratch, dump)
        check("restore into the scratch database", r.returncode == 0, r.stderr[:300])
        t_restore = time.monotonic() - t0
        after = counts(scratch)
        diff = {t: (before.get(t), after.get(t)) for t in set(before) | set(after) if before.get(t) != after.get(t)}
        check(f"every table has the same number of rows ({len(before)} tables, {sum(before.values())} rows)", diff == {}, str(diff)[:300])
        recs = sql(scratch, "SELECT record_id FROM ledger_dailyrecord ORDER BY 1").split("\n")
        recs = [x for x in recs if x]
        bad = [(x, sql(scratch, f"SELECT bad_seq || ' ' || problem FROM imi_verify_chain('{x}')")) for x in recs]
        bad = [b for b in bad if b[1]]
        check(f"imi_verify_chain passes on every record of the copy ({len(recs)} records)", bad == [], str(bad[:3]))
        # real sign-in S2/S5 (design 3.4): the account history's own chain, and the database's mark, survive the backup
        acc = sql(scratch, "SELECT coalesce(string_agg(bad_event || ' ' || problem, '; '), '') FROM imi_verify_account_chain()")
        n_acc = sql(scratch, "SELECT count(*) FROM people_accountevent")
        check(f"imi_verify_account_chain passes on the copy ({n_acc} account history lines)", acc == "", acc)
        check("the database's mark (real or made-up) is the same in the copy",
              sql(scratch, "SELECT coalesce(imi_database_kind(), 'none')") == sql(SRC, "SELECT coalesce(imi_database_kind(), 'none')"))
        # tamper one old line in the SCRATCH copy only
        victim = sql(scratch, "SELECT e.record_id || '|' || e.chain_seq || '|' || e.ref_id FROM ledger_ledgerevent e WHERE e.event_type = 'entry' "
                              "ORDER BY e.id LIMIT 1")
        if victim:
            rid, seq, ref = victim.split("|")
            sql(scratch, f"ALTER TABLE ledger_entry DISABLE TRIGGER USER; UPDATE ledger_entry SET answer = coalesce(answer, '') || ' (changed by hand)' "
                         f"WHERE entry_id = '{ref}'; ALTER TABLE ledger_entry ENABLE TRIGGER USER;")
            found = sql(scratch, f"SELECT bad_seq || ' ' || problem FROM imi_verify_chain('{rid}')")
            check(f"a line changed by hand in the copy is named by imi_verify_chain (line {seq})", found.startswith(f"{seq} content changed"), found)
            check("imi_dev itself is untouched by the tamper", sql(SRC, f"SELECT count(*) FROM imi_verify_chain('{rid}')") == "0")
        else:
            check("there is at least one ledger line to tamper with", False, "imi_dev has no entries: run a smoke or browser test first")
    finally:
        r = run("dropdb", scratch)
        check(f"scratch database {scratch} dropped by the drill (its own scratch)", r.returncode == 0, r.stderr[:200])
    took = time.monotonic() - t0
    print(f"\ndrill took {took:.1f} s (dump + restore {t_restore:.1f} s); {len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
