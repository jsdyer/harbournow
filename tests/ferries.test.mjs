import assert from 'node:assert/strict';
import {test} from 'node:test';
import {halifaxHour,vancouverHour} from '../web/ferries.mjs';

test('Halifax weights an hour by contributing dates and keeps zero distinct from no report', () => {
  const cells = [['FerryWH','2026-09',1,8,12,3], ['FerryWH','2026-10',4,8,4,1],
    ['FerryWH','2026-09',5,8,0,1], ['FerryHW','2026-10',0,8,99,1], ['FerryWH','2026-10',0,9,99,1]];
  assert.deepEqual(halifaxHour(cells,'FerryWH','work',8),{mean:4,dates:4});
  assert.deepEqual(halifaxHour(cells,'FerryWH','sat',8),{mean:0,dates:1});
  assert.deepEqual(halifaxHour(cells,'FerryWH','sun',8),{mean:null,dates:0});
});

test('SeaBus retains the published direction, day type and seasonal mean', () => {
  const data = {entries:{'2025|Fall|MF':{Northbound:{8:341.5},Southbound:{8:0}}}};
  assert.deepEqual(vancouverHour(data,'2025|Fall','MF','Northbound',8),{mean:341.5,dates:null});
  assert.deepEqual(vancouverHour(data,'2025|Fall','MF','Southbound',8),{mean:0,dates:null});
  assert.deepEqual(vancouverHour(data,'2025|Fall','Sun/Hol','Northbound',8),{mean:null,dates:null});
});
