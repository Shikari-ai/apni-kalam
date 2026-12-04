import test from 'node:test';
import assert from 'node:assert/strict';
import { checkSeal, sealDigits } from '../web/seal.js';

const SEAL = '3F9A-12C4-0B7E-55D1';

test('seal: the code as written at the exam matches, in any case and with any separators', () => {
  assert.equal(checkSeal(SEAL, '3F9A-12C4-0B7E-55D1'), 'match');
  assert.equal(checkSeal(SEAL, '3f9a 12c4 0b7e 55d1'), 'match');
  assert.equal(checkSeal(SEAL, '3f9a12c40b7e55d1'), 'match');
});

test('seal: the whole 64-character fingerprint of that entry also matches', () => {
  assert.equal(checkSeal(SEAL, '3f9a12c40b7e55d1' + 'a'.repeat(48)), 'match');
});

test('seal: one character off does not match; too short asks for all 16', () => {
  assert.equal(checkSeal(SEAL, '3F9A-12C4-0B7E-55D2'), 'mismatch');
  assert.equal(checkSeal(SEAL, '3F9A-12C4'), 'short');
  assert.equal(checkSeal(SEAL, ''), 'short');
  assert.equal(checkSeal('', SEAL), 'short');
});

test('seal: only hex characters count', () => {
  assert.equal(sealDigits(' 3F9A–12C4 '), '3f9a12c4');
});
