'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');

const { runMain } = require('../scripts/hooks/evaluate-session');

function withStubbedExit(fn) {
  const exits = [];
  const errors = [];
  const origExit = process.exit;
  const origError = console.error;

  process.exit = (code) => {
    exits.push(code);
  };
  console.error = (...args) => {
    errors.push(args.map(String).join(' '));
  };

  return fn({ exits, errors }).finally(() => {
    process.exit = origExit;
    console.error = origError;
  });
}

test('runMain returns a promise (chains async runner)', () => {
  const result = runMain('{}', async () => {});
  assert.equal(typeof result?.then, 'function');
});

test('runMain catches sync throw from async runner', async () => {
  await withStubbedExit(async ({ exits, errors }) => {
    await runMain('{}', async () => {
      throw new Error('runner failed');
    });

    assert.deepEqual(exits, [0]);
    assert.equal(errors.length, 1);
    assert.match(errors[0], /runner failed/);
  });
});

test('runMain catches promise rejection from async runner', async () => {
  await withStubbedExit(async ({ exits, errors }) => {
    await runMain('{}', () => Promise.reject(new Error('async reject')));

    assert.deepEqual(exits, [0]);
    assert.match(errors[0], /async reject/);
  });
});
