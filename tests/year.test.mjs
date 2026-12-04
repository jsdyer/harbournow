import test from 'node:test';
import assert from 'node:assert/strict';
import {buildYear} from '../web/vessel-register/year.mjs';

test('registry build year handles month codes without guessing malformed dates', () => {
  assert.equal(buildYear('199100'), '1991');
  assert.equal(buildYear('202505'), '2025');
  assert.equal(buildYear('2018'), '2018');
  for (const value of ['', '20', '20201', '2023058.0', '201913']) assert.equal(buildYear(value), '');
});
