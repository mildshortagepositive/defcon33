'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');

const HOOKS_DIR = path.join(__dirname, '..', 'scripts', 'hooks');
const AD_HOC_STDIN = /process\.stdin\.on\(['"]data['"]/;

test('scripts/hooks do not use ad-hoc stdin listeners', () => {
  const files = fs.readdirSync(HOOKS_DIR).filter((name) => name.endsWith('.js'));
  const violations = [];

  for (const file of files) {
    const content = fs.readFileSync(path.join(HOOKS_DIR, file), 'utf8');
    if (AD_HOC_STDIN.test(content)) {
      violations.push(file);
    }
  }

  assert.equal(
    violations.length,
    0,
    `Use readHookStdin from scripts/lib/utils instead of inline stdin in: ${violations.join(', ')}`
  );
});

test('scripts/hooks that read stdin import readHookStdin', () => {
  const files = fs.readdirSync(HOOKS_DIR).filter((name) => name.endsWith('.js'));
  const violations = [];

  for (const file of files) {
    const content = fs.readFileSync(path.join(HOOKS_DIR, file), 'utf8');
    if (!content.includes('readHookStdin')) {
      continue;
    }
    if (!/require\(['"]\.\.\/lib\/utils['"]\)/.test(content)) {
      violations.push(file);
    }
  }

  assert.equal(violations.length, 0, `readHookStdin used without utils import: ${violations.join(', ')}`);
});
