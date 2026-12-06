# Sourced by run-all-tests.sh (and by its test). One stage = one command run on its own, never inside a pipeline.
#
#   stage LABEL SHOW_REGEX COMPLETE_REGEX COMMAND...
#
# The command's output goes to a file; its OWN exit status is kept (a pipeline into tail or grep would replace it with the
# status of the last command in the pipe). SHOW_REGEX picks the lines to print. COMPLETE_REGEX, when not empty, must match at
# least one output line: a suite that exits 0 without printing its completion line has not shown that it ran to the end.
# Any problem sets `fail=1`; nothing ever resets it. Needs $TMPD (a scratch folder) and $fail set by the caller.
stage() {
  _label=$1; _show=$2; _complete=$3; shift 3
  _out="$TMPD/stage-$$-$(date +%s)-$RANDOM.txt"
  printf '== %s\n' "$_label"
  "$@" < /dev/null > "$_out" 2>&1
  _st=$?
  [ -z "$_show" ] || grep -E "$_show" "$_out" | tail -n 25
  if [ "$_st" -ne 0 ]; then
    printf '   FAILED: exit status %s\n' "$_st"
    fail=1
  elif [ -n "$_complete" ] && ! grep -Eq "$_complete" "$_out"; then
    printf '   FAILED: no completion line (looked for: %s)\n' "$_complete"
    fail=1
  fi
}
