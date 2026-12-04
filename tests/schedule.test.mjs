import {harbourZone} from '../web/core.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {coverageText, nextCalls} from '../web/schedule.mjs';

const stamp = new Date('2027-06-01T05:30:00Z');
const schedule = {timezone: 'America/Vancouver', season: 2027, count: 3, status: 'ok',
  checked_at: '2027-05-31T10:00:00Z', attempted_at: '2027-05-31T10:00:00Z',
  calls: [
    {ship:'Past', date:'2027-05-31', arrival:'06:00', departure_at:'2027-06-01T04:00:00Z'},
    {ship:'Port-local today', date:'2027-05-31', arrival:null, departure_at:null},
    {ship:'Tomorrow', date:'2027-06-01', arrival:'07:00', departure_at:null},
  ]};

test('the local date can still be yesterday in UTC and elapsed departures are omitted', () => {
  assert.deepEqual(nextCalls(schedule,stamp).map(c => c.ship), ['Port-local today','Tomorrow']);
  assert.deepEqual(nextCalls({...schedule,timezone:'America/Halifax'},stamp).map(c => c.ship), ['Tomorrow']);
  assert.deepEqual(nextCalls(schedule,new Date('2028-01-01T12:00Z')), []);
});

test('scheduled rows have stable date and known-arrival ordering; missing times survive', () => {
  const rows = ['17:00',null,'07:00'].map((arrival,i) => ({date:'2027-06-12',ship:String(i),arrival}));
  assert.deepEqual(nextCalls({...schedule,calls:rows},stamp,2).map(c => c.arrival), ['07:00','17:00']);
  assert.equal(nextCalls({...schedule,calls:rows},stamp)[2].arrival,null);
});

test('source failures and releases carry distinct check-time language', () => {
  assert.match(coverageText({...schedule,status:'retained'},stamp),/latest source check failed/);
  assert.match(coverageText({...schedule,checked_at:'2025-01-01T00:00Z'},stamp),/more than three days/);
  assert.match(coverageText({...schedule,status:'pending',checked_at:null},stamp),/yet to release/);
  assert.match(coverageText({...schedule,status:'unavailable',checked_at:null},stamp),/no verified call table/);
});

test('Vancouver stays on UTC−7 after the final spring change, including winter midnight', () => {
  const zone = 'America/Vancouver';
  assert.equal(harbourZone(zone,new Date('2026-03-08T09:59:59Z')),zone);
  assert.equal(harbourZone(zone,new Date('2026-03-08T10:00:00Z')),'Etc/GMT+7');
  const now = new Date('2026-12-04T07:30Z');
  assert.equal(harbourZone('America/Halifax',now),'America/Halifax');
  const calls = [{date:'2026-12-03',ship:'Yesterday'}, {date:'2026-12-04',ship:'Today'}];
  assert.deepEqual(nextCalls({...schedule,calls},now),[calls[1]]);
});
