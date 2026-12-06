// scripts/push-to-master.sh: one writer, refuses a changed master, never deletes. Uses throw-away repositories.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, copyFileSync, mkdirSync, readdirSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const SCRIPT = join(root, 'scripts', 'push-to-master.sh');
const ID = ['-c', 'user.name=t', '-c', 'user.email=t@invalid'];

function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { encoding: 'utf8', ...opts });
  return { status: r.status, out: (r.stdout || '') + (r.stderr || '') };
}
function git(cwd, ...args) {
  const r = run('git', [...ID, ...args], { cwd });
  assert.equal(r.status, 0, `git ${args.join(' ')} failed: ${r.out}`);
  return r.out.trim();
}

function setup() {
  const tmp = mkdtempSync(join(tmpdir(), 'imi-push-'));
  const master = join(tmp, 'master');
  const work = join(tmp, 'work');
  mkdirSync(master);
  git(master, 'init', '-q', '-b', 'main');
  git(master, 'config', 'receive.denyCurrentBranch', 'updateInstead');
  writeFileSync(join(master, '.gitignore'), '_bundles/\n*.bundle\n');
  writeFileSync(join(master, 'a.txt'), 'one\n');
  git(master, 'add', '.');
  git(master, 'commit', '-q', '-m', 'init');
  git(tmp, 'clone', '-q', master, work);
  mkdirSync(join(work, 'scripts'));
  copyFileSync(SCRIPT, join(work, 'scripts', 'push-to-master.sh'));
  git(work, 'add', '.');
  git(work, 'commit', '-q', '-m', 'add script');
  return { tmp, master, work };
}
function push(ctx) {
  return run('sh', [join(ctx.work, 'scripts', 'push-to-master.sh')], { env: { ...process.env, IMI_MASTER: ctx.master } });
}
function bundles(ctx) {
  const d = join(ctx.master, '_bundles');
  return existsSync(d) ? readdirSync(d).sort() : [];
}

test('a clean push moves the commit to the master and writes one verified bundle', () => {
  const ctx = setup();
  writeFileSync(join(ctx.work, 'b.txt'), 'two\n');
  git(ctx.work, 'add', '.');
  git(ctx.work, 'commit', '-q', '-m', 'add b');
  const r = push(ctx);
  assert.equal(r.status, 0, r.out);
  assert.equal(git(ctx.master, 'rev-parse', 'HEAD'), git(ctx.work, 'rev-parse', 'HEAD'));
  assert.equal(readFileSync(join(ctx.master, 'b.txt'), 'utf8').replace(/\r\n/g, '\n'), 'two\n'); // the master's files moved with it (git on Windows may write CRLF)
  assert.equal(git(ctx.master, 'status', '--porcelain'), '');             // and the master is still clean (bundle folder is ignored)
  const b = bundles(ctx);
  assert.equal(b.length, 1);
  assert.equal(run('git', ['bundle', 'verify', join(ctx.master, '_bundles', b[0])]).status, 0);
});

test('a second push adds a second bundle and deletes nothing', () => {
  const ctx = setup();
  writeFileSync(join(ctx.work, 'b.txt'), '2\n');
  git(ctx.work, 'add', '.'); git(ctx.work, 'commit', '-q', '-m', 'b');
  assert.equal(push(ctx).status, 0);
  const first = bundles(ctx);
  writeFileSync(join(ctx.work, 'c.txt'), '3\n');
  git(ctx.work, 'add', '.'); git(ctx.work, 'commit', '-q', '-m', 'c');
  assert.equal(push(ctx).status, 0);
  const second = bundles(ctx);
  assert.equal(second.length, 2);
  for (const f of first) assert.ok(second.includes(f), `${f} must still be there`);
  // pushing again with nothing new writes no new bundle
  assert.equal(push(ctx).status, 0);
  assert.equal(bundles(ctx).length, 2);
});

test('refuses when the master has a changed tracked file, and leaves that file as it is', () => {
  const ctx = setup();
  writeFileSync(join(ctx.work, 'b.txt'), '2\n');
  git(ctx.work, 'add', '.'); git(ctx.work, 'commit', '-q', '-m', 'b');
  const before = git(ctx.master, 'rev-parse', 'HEAD');
  writeFileSync(join(ctx.master, 'a.txt'), 'edited by hand\n');
  const r = push(ctx);
  assert.notEqual(r.status, 0);
  assert.match(r.out, /REFUSED.*master has local changes/);
  assert.equal(git(ctx.master, 'rev-parse', 'HEAD'), before);
  assert.equal(readFileSync(join(ctx.master, 'a.txt'), 'utf8'), 'edited by hand\n');
  assert.deepEqual(bundles(ctx), []);
});

test('refuses when a stray file (for example an OneDrive conflict copy) sits in the master', () => {
  const ctx = setup();
  writeFileSync(join(ctx.work, 'b.txt'), '2\n');
  git(ctx.work, 'add', '.'); git(ctx.work, 'commit', '-q', '-m', 'b');
  writeFileSync(join(ctx.master, 'a-conflict-copy.txt'), 'x\n');
  const r = push(ctx);
  assert.notEqual(r.status, 0);
  assert.match(r.out, /REFUSED/);
  assert.ok(existsSync(join(ctx.master, 'a-conflict-copy.txt')));
  assert.deepEqual(bundles(ctx), []);
});

test('refuses when the working copy has uncommitted changes', () => {
  const ctx = setup();
  writeFileSync(join(ctx.work, 'b.txt'), 'not committed\n');
  const r = push(ctx);
  assert.notEqual(r.status, 0);
  assert.match(r.out, /REFUSED.*uncommitted/);
});

test('the script contains no delete, force or reset commands', () => {
  const text = readFileSync(SCRIPT, 'utf8').split('\n').filter((l) => !l.trim().startsWith('#')).join('\n');
  for (const bad of [/\brm\s/, /--force/, /push\s+-f\b/, /reset\s+--hard/, /clean\s+-f/, /\bfind\b.*-delete/]) {
    assert.ok(!bad.test(text), `script must not match ${bad}`);
  }
});
