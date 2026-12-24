import test from 'node:test';
import assert from 'node:assert/strict';
import { defaultEdition, estimate } from '../web/pilotage-fees/fees.mjs';
const baseline = { route:'vancouver', length:180, breadth:30, draught:10, minutes:300, pilots:1, notice:'normal' };
const price = changes => estimate({...baseline, ...changes}).subtotal.toFixed(2);

test('one launch, one travel charge and every started hour', () => {
  assert.equal(estimate(baseline).units, 540);
  assert.equal(price({}), '6401.22');
  assert.equal(price({minutes:301}), '6707.30');
  assert.equal(price({route:'rupert'}), '8875.22');
});
test('only size and time double, two pilots share one boat, night order adds once', () => {
  assert.equal(price({christmas:true, pilots:2, notice:'night'}),
    (2*(540*6.0979*1.8+10*306.0717)+578+126+2*733+83+58+2449).toFixed(2));
  assert.equal(price({notice:'day'}), '7625.22');
});
test('combined minimum and limits', () => {
  assert.equal(price({length:40,breadth:10,draught:2,minutes:60}), '2995.00');
  assert.equal(estimate({...baseline,minutes:480}).hours,8);
  for (const changes of [{length:226},{minutes:481},{minutes:0},{draught:NaN},{route:'unknown'},{pilots:3}])
    assert.throws(() => price(changes), RangeError);
});
test('2027 starts at midnight in coastal B.C. and keeps the 2026 guide selectable', () => {
  assert.equal(defaultEdition(Date.parse('2027-01-01T06:59:59Z')), '2026');
  assert.equal(defaultEdition(Date.parse('2027-01-01T07:00:00Z')), '2027');
  assert.equal(price({edition:'2026'}), '6401.22');
  assert.throws(() => price({edition:'2028'}), RangeError);
});
test('2027 schedules, minimum, second pilot and Christmas short order', () => {
  const next = changes => price({edition:'2027', ...changes});
  assert.equal(next({}), '6584.88');
  assert.equal(next({minutes:301}), '6900.13');
  assert.equal(next({route:'rupert'}), '9133.88');
  assert.equal(next({notice:'day'}), '7845.88');
  assert.equal(next({length:40,breadth:10,draught:2,minutes:60}), '3077.00');
  assert.equal(next({christmas:true, pilots:2, notice:'night'}),
    (2*(540*6.2808*1.8+10*315.25)+595+126+2*755+83+58+2522).toFixed(2));
});
