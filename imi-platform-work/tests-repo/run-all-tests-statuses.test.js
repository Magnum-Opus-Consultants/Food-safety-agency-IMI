// Codex round 1, appendix (13 Nov 2026): scripts/run-all-tests.sh must keep the REAL exit status of every stage.
// It used to pipe each suite into tail or grep (`cmd | tail -3 || fail=1`), so a failing suite whose last words were harmless
// passed, and browser success was guessed from filtered text. A stage now runs the command with its output in a file, keeps
// the command's own status, and (where the suite prints one) also requires an explicit completion line.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const HELPER = join(root, 'scripts', '_stage.sh');

// Runs `stage` from the helper in a clean shell and reports the shell's final `fail` value and what was printed.
function runStage(args) {
  const script = `. '${HELPER}'; TMPD=$(mktemp -d); fail=0; stage ${args}; echo "FAIL=$fail"`;
  const r = spawnSync('sh', ['-c', script], { encoding: 'utf8' });
  return { out: (r.stdout || '') + (r.stderr || ''), failed: /FAIL=1/.test(r.stdout || '') };
}

test('a command that fails keeps its status even when its last words look harmless', () => {
  const r = runStage(`"label" "ok" "" sh -c 'echo "everything ok"; exit 3'`);
  assert.equal(r.failed, true, r.out);
  assert.match(r.out, /exit status 3/);
});

test('a command that succeeds and prints its completion line passes', () => {
  const r = runStage(`"label" "passed" "^[0-9]+ passed, 0 failed$" sh -c 'echo "12 passed, 0 failed"'`);
  assert.equal(r.failed, false, r.out);
});

test('exit status 0 without the completion line is a failure (success is never guessed from filtered text)', () => {
  const r = runStage(`"label" "passed" "^[0-9]+ passed, 0 failed$" sh -c 'echo "PASS a check"; exit 0'`);
  assert.equal(r.failed, true, r.out);
  assert.match(r.out, /no completion line/);
});

test('a completion line with exit status 1 is still a failure', () => {
  const r = runStage(`"label" "passed" "^[0-9]+ passed, 0 failed$" sh -c 'echo "12 passed, 0 failed"; exit 1'`);
  assert.equal(r.failed, true, r.out);
});

test('an earlier failure is not forgotten by a later passing stage', () => {
  const script = `. '${HELPER}'; TMPD=$(mktemp -d); fail=0; stage a "" "" false; stage b "" "" true; echo "FAIL=$fail"`;
  const r = spawnSync('sh', ['-c', script], { encoding: 'utf8' });
  assert.match(r.stdout, /FAIL=1/);
});

test('run-all-tests.sh runs every stage through the helper and masks no status with a pipeline', () => {
  const src = readFileSync(join(root, 'scripts', 'run-all-tests.sh'), 'utf8');
  assert.match(src, /_stage\.sh/);
  const code = src.split('\n').filter((l) => !l.trim().startsWith('#'));
  const piped = code.filter((l) => /\|\s*(tail|grep|head)\b/.test(l) && !/^\s*(left|\[)/.test(l));
  assert.deepEqual(piped, [], 'a pipeline would hide the status of the command before it: ' + piped.join(' / '));
});
