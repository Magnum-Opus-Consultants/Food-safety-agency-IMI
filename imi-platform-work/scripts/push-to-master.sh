#!/bin/sh
# Push ~/imi-platform to the master repository on OneDrive and write one git bundle.
#
# This is the ONLY thing that writes into IMI/Platform/ (one writer). Nobody edits there.
#   1. refuses unless the master has no local changes (and is on branch main);
#   2. refuses unless this working copy is clean, on main, and ahead of the master;
#   3. git push (a plain, non-forced push: the master accepts it into its checked-out branch);
#   4. writes one bundle (the whole history in one file) to IMI/Platform/_bundles/ and checks it.
# Nothing is deleted or overwritten: old bundles stay; an existing bundle is never replaced.
set -eu
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR

fail() { echo "push-to-master: REFUSED: $*" >&2; exit 1; }

WORK=$(cd "$(dirname "$0")/.." && pwd -P)
MASTER="${IMI_MASTER:-$HOME/Library/CloudStorage/OneDrive-FoodSafetyAgency(Pty)Ltd/Projects/IMI/Platform}"
[ -d "$MASTER" ] || fail "master folder not found: $MASTER"
MASTER=$(cd "$MASTER" && pwd -P)

[ "$WORK" != "$MASTER" ] || fail "run this from the working copy (~/imi-platform), never from the master"
# The top folder of a git working copy, written the way pwd -P writes it (git on Windows answers C:/..., the shell /c/...: same folder).
top() { t=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 0; (cd "$t" && pwd -P); }
[ "$(top "$WORK")" = "$WORK" ] || fail "$WORK is not a git working copy"
[ "$(top "$MASTER")" = "$MASTER" ] || fail "$MASTER is not a git repository"

[ "$(git -C "$MASTER" symbolic-ref --short HEAD)" = "main" ] || fail "the master is not on branch main"
MSTAT=$(git -C "$MASTER" status --porcelain)
if [ -n "$MSTAT" ]; then
  echo "$MSTAT" >&2
  fail "the master has local changes (listed above). Nothing was pushed. Someone wrote into IMI/Platform/ by hand or OneDrive made a copy; look before doing anything."
fi

[ "$(git -C "$WORK" symbolic-ref --short HEAD)" = "main" ] || fail "the working copy is not on branch main"
WSTAT=$(git -C "$WORK" status --porcelain)
if [ -n "$WSTAT" ]; then
  echo "$WSTAT" >&2
  fail "the working copy has uncommitted changes (listed above). Commit first."
fi

ORIGIN=$(git -C "$WORK" remote get-url origin)
ORIGIN=$(cd "$ORIGIN" 2>/dev/null && pwd -P || echo "$ORIGIN")
[ "$ORIGIN" = "$MASTER" ] || fail "the working copy's origin is not the master ($ORIGIN)"

MHEAD=$(git -C "$MASTER" rev-parse HEAD)
WHEAD=$(git -C "$WORK" rev-parse HEAD)
if [ "$MHEAD" != "$WHEAD" ]; then
  git -C "$WORK" cat-file -e "$MHEAD^{commit}" 2>/dev/null || fail "the master has a commit this working copy does not have; fetch first"
  git -C "$WORK" merge-base --is-ancestor "$MHEAD" "$WHEAD" || fail "the master is not an ancestor of the working copy; fetch and reconcile first"
  git -C "$WORK" push origin main
else
  echo "push-to-master: the master is already at $(git -C "$WORK" rev-parse --short HEAD)"
fi

[ "$(git -C "$MASTER" rev-parse HEAD)" = "$WHEAD" ] || fail "after the push the master is not at the working copy's commit"
[ -z "$(git -C "$MASTER" status --porcelain)" ] || fail "after the push the master has local changes"

SHORT=$(git -C "$WORK" rev-parse --short=10 HEAD)
mkdir -p "$MASTER/_bundles"
if ls "$MASTER/_bundles"/*-"$SHORT".bundle >/dev/null 2>&1; then
  echo "push-to-master: a bundle for $SHORT already exists; none written"
else
  TMPD=$(mktemp -d "${TMPDIR:-/tmp}/imi-bundle.XXXXXX")
  NAME="imi-platform-$(date +%Y%m%d-%H%M%S)-$SHORT.bundle"
  git -C "$WORK" bundle create "$TMPD/$NAME" --all >/dev/null 2>&1
  git -C "$WORK" bundle verify "$TMPD/$NAME" >/dev/null 2>&1 || fail "the new bundle did not verify"
  cp -n "$TMPD/$NAME" "$MASTER/_bundles/$NAME"
  git -C "$WORK" bundle verify "$MASTER/_bundles/$NAME" >/dev/null 2>&1 || fail "the copied bundle did not verify"
  echo "push-to-master: bundle written: _bundles/$NAME ($(wc -c < "$MASTER/_bundles/$NAME" | tr -d ' ') bytes)"
fi
echo "push-to-master: done. master is at $SHORT"
