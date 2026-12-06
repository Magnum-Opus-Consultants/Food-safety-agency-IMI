#!/bin/sh
# Every test suite of slice 1, in order. A skip is not a pass: any failure (or a missing piece) exits non-zero.
# Every stage keeps the REAL exit status of its command (no pipeline in between) and, where the suite prints one, must also
# print its completion line (see scripts/_stage.sh; Codex round 1 appendix, 13 Nov 2026).
# Needs: the database running (sh scripts/db-start.sh). Starts and stops its own servers on 3471 and 3481.
# Writes NOTHING outside ~/imi-platform except: test databases on port 5434, alert files in ~/imi-dev/mail-catcher
# (development test inbox, .invalid addresses only), and nothing else. Never touches port 5432.
set -u
HERE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$HERE"
TMPD=$(mktemp -d "${TMPDIR:-/tmp}/imi-tests.XXXXXX")
fail=0
. "$HERE/scripts/_stage.sh"

# A skip is not a pass. Part 1 had ONE planned skip (the A3 placeholder that waited for A9); A9 (part 2, 17 Nov 2026) made it a real test,
# so the Django stage must now print a bare "OK": any "OK (skipped=N)" fails the run.
stage "Django (program and database rules)" "^(Ran |OK|FAILED)" "^OK$" sh scripts/run-django.sh test --noinput
stage "repository and phone-logic tests (Node)" "^ℹ (tests|pass|fail)" "^ℹ fail 0$" node --test tests-repo/*.test.js
stage "build the front end for the browser tests" "" "" sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
# test_form_v2_walk publishes form v2 in the database; the other walks stay on v1 because the harness pins their test phone to v1
# (tests-browser/harness.py, FORM VERSION PIN), so every walk runs in this one set, in any order and on any later run.
for t in test_health_page test_manager_page test_phone_page test_dropped_connection test_conflict_settle test_close_and_correction test_end_to_end test_review_outbox test_findings test_second_mail test_one_more_decision test_manager_refresh test_decision_out_of_date test_late_messages test_unseen_change test_join_open_day test_codex_f1_shared_phone test_codex_f6_atomic_store test_codex_f5_seen_sequence test_codex_f4_server_picture test_codex_critical_gates_nothing test_codex_f2_manager_stale test_codex_r2_stop_and_waiting_may test_fix_p2_shift_limit test_fix_p2_manager_overrule test_fix_p2_correction_refused test_fix_p2_manager_signout test_fix_p2_back_button test_fix_p2_input_limits test_fix_p2_labels test_fix_p2_small_items test_form_v2_walk test_car_major_two_rounds test_car_critical_gates_nothing test_car_supplier_close_no_reply test_car_withdraw_replace test_car_fsa_staff test_car_follow_up_offline test_car_rm_correction test_car_vet_check test_car_staff_picklist test_ui_inspector_on_office_page test_fix4_register_window test_fix4_long_text test_p3_register_c test_p3_print_audience test_p3_stable_selection test_p3_print_media test_fix6_car_save_failed test_signin_real_switch_off test_fix7_phone_owner_migration test_fix7_print_drops_with_car test_fix8_older_page_signin test_fix8_two_tabs_salt; do
  stage "browser: $t" "[Pp]assed|PASSED|^FAIL|Error" "(^[0-9]+ passed, 0 failed|^ALL PASSED: 0 failed)$" python3 "tests-browser/$t.py"
done
stage "backup and restore drill" "failed|FAIL" "; 0 failed$" python3 scripts/backup_drill.py

left=$(lsof -nP -iTCP:3471 -iTCP:3481 -iTCP:3489 -sTCP:LISTEN -t 2>/dev/null)
[ -z "$left" ] || { echo "servers left running: $left"; fail=1; }
rm -rf "$TMPD"
[ "$fail" = 0 ] && echo "ALL SUITES PASSED" || echo "SOMETHING FAILED (see above)"
exit $fail
