import test from 'node:test';
import assert from 'node:assert/strict';
import {matcher} from '../web/vessel-register/match.mjs';
const boat=['Test','Large','123456','9123456','199100','MONTRÉAL'];
test('official and IMO numbers cannot cross-match',()=>{
  assert.ok(matcher('123-456','official','Large')(boat));
  assert.ok(!matcher('123456','imo','')(boat));
  assert.ok(matcher('IMO 9123456','imo','')(boat));
  assert.ok(matcher('IMO-9123456','','')(boat));
  assert.ok(!matcher('12345','official','')(boat));
});
test('port, name, register and displayed build year remain distinct',()=>{
  assert.ok(matcher('montreal','port','')(boat));
  assert.ok(!matcher('montreal','name','')(boat));
  assert.ok(!matcher('montreal','port','Small')(boat));
  assert.ok(matcher('1991','','')(boat));
  assert.ok(!matcher('199100','','')(boat));
});
