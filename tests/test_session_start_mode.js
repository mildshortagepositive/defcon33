'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('child_process');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const { getSessionStartMode } = require('../scripts/hooks/session-start');

const SESSION_START_MODE_SKIP = 'skip';
const SESSION_START_MODE_INVALID = 'invalid';

function payload(obj) {
  return JSON.stringify(obj);
}

test('getSessionStartMode: empty or whitespace -> null (TTY / no payload)', () => {
  assert.equal(getSessionStartMode(''), null);
  assert.equal(getSessionStartMode('   '), null);
});

test('getSessionStartMode: invalid JSON -> invalid', () => {
  assert.equal(getSessionStartMode('{not json'), SESSION_START_MODE_INVALID);
});

test('getSessionStartMode: hookName SessionStart matrix', () => {
  assert.equal(getSessionStartMode(payload({ hookName: 'SessionStart:startup' })), 'startup');
  assert.equal(getSessionStartMode(payload({ hookName: 'SessionStart:resume' })), 'resume');
  assert.equal(getSessionStartMode(payload({ hookName: 'SessionStart:clear' })), 'clear');
  assert.equal(getSessionStartMode(payload({ hookName: 'SessionStart:compact' })), 'compact');
  assert.equal(getSessionStartMode(payload({ hookName: 'SessionStart:unknown' })), SESSION_START_MODE_SKIP);
});

test('getSessionStartMode: hook_event_name SessionStart matrix', () => {
  assert.equal(getSessionStartMode(payload({ hook_event_name: 'SessionStart', source: 'resume' })), 'resume');
  assert.equal(getSessionStartMode(payload({ hook_event_name: 'SessionStart', source: 'bogus' })), SESSION_START_MODE_SKIP);
});

test('getSessionStartMode: _cursor hook_event_name matrix', () => {
  assert.equal(
    getSessionStartMode(payload({ _cursor: { hook_event_name: 'sessionstart' } })),
    'startup'
  );
  assert.equal(
    getSessionStartMode(payload({ _cursor: { hook_event_name: 'sessionstart:resume' } })),
    'resume'
  );
  assert.equal(
    getSessionStartMode(payload({ _cursor: { hook_event_name: 'SessionStart:compact' } })),
    'compact'
  );
  assert.equal(
    getSessionStartMode(payload({ _cursor: { hook_event_name: 'sessionstart:unknown' } })),
    SESSION_START_MODE_SKIP
  );
  assert.equal(
    getSessionStartMode(payload({ _cursor: { hook_event_name: 'other' } })),
    SESSION_START_MODE_SKIP
  );
});

test('getSessionStartMode: unrelated payload -> skip', () => {
  assert.equal(getSessionStartMode(payload({ session_id: 'smoke-test' })), SESSION_START_MODE_SKIP);
});

function runReadHookStdinSubprocess(scriptBody, { closeStdin = true, timeoutMs = 5000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      ['-e', scriptBody],
      { cwd: ROOT, stdio: ['pipe', 'pipe', 'pipe'] }
    );

    let stdout = '';
    let stderr = '';
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => { stdout += chunk; });
    child.stderr.on('data', (chunk) => { stderr += chunk; });

    const timer = setTimeout(() => {
      child.kill('SIGTERM');
      reject(new Error(`subprocess timed out\nstdout: ${stdout}\nstderr: ${stderr}`));
    }, timeoutMs);

    child.on('close', (code) => {
      clearTimeout(timer);
      if (code !== 0) {
        reject(new Error(`exit ${code}\nstdout: ${stdout}\nstderr: ${stderr}`));
        return;
      }
      resolve(stdout.trim());
    });

    if (closeStdin) {
      child.stdin.end('');
    }
  });
}

test('readHookStdin: closed empty pipe resolves to empty string', async () => {
  const utilsPath = path.join(ROOT, 'scripts/lib/utils.js');
  const out = await runReadHookStdinSubprocess(`
    require('${utilsPath.replace(/\\/g, '\\\\')}').readHookStdin({ timeoutMs: 1000 })
      .then((s) => { process.stdout.write(JSON.stringify(s)); });
  `);
  assert.equal(JSON.parse(out), '');
});

test('readHookStdin: reads piped payload before close', async () => {
  const utilsPath = path.join(ROOT, 'scripts/lib/utils.js');
  const payloadText = '{"hookName":"SessionStart:resume"}';
  const out = await new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      ['-e', `
        require('${utilsPath.replace(/\\/g, '\\\\')}').readHookStdin({ timeoutMs: 1000 })
          .then((s) => { process.stdout.write(JSON.stringify(s)); });
      `],
      { cwd: ROOT, stdio: ['pipe', 'pipe', 'pipe'] }
    );

    let stdout = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk) => { stdout += chunk; });
    child.on('close', (code) => {
      if (code !== 0) reject(new Error(`exit ${code}`));
      else resolve(stdout.trim());
    });
    child.stdin.write(payloadText);
    child.stdin.end();
  });
  assert.equal(JSON.parse(out), payloadText);
});

test('readHookStdin: timeout when pipe never closes', async () => {
  const utilsPath = path.join(ROOT, 'scripts/lib/utils.js');
  const started = Date.now();
  const out = await runReadHookStdinSubprocess(`
    require('${utilsPath.replace(/\\/g, '\\\\')}').readHookStdin({ timeoutMs: 200 })
      .then((s) => { process.stdout.write(JSON.stringify(s)); });
  `, { closeStdin: false, timeoutMs: 3000 });
  const elapsed = Date.now() - started;
  assert.equal(JSON.parse(out), '');
  assert.ok(elapsed >= 150 && elapsed < 2000, `expected ~200ms timeout, got ${elapsed}ms`);
});
