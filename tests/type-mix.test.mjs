import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {breakdown,classify} from '../web/type-mix.mjs';
const read=name=>JSON.parse(fs.readFileSync(new URL('../web/'+name,import.meta.url)));
const samples=read('type-example.json').samples;
test('sailing, pleasure, cargo and unknowns stay distinct',()=>{
 assert.equal(classify(36),'Sailing vessels');assert.equal(classify(37),'Pleasure craft');
 assert.equal(classify(0),'Unknown type');assert.equal(classify(null),'Unknown type');
 assert.equal(classify(79),'Cargo');
});
test('saved harbour totals include unknowns and distinguish largest from majority',()=>{
 const [a,b]=samples.map(s=>breakdown(Object.entries(s.counts)));
 assert.equal(a.total,27);assert.equal(a.rows[0].name,'Tug');assert.equal(a.rows[0].n,8);
 assert.equal(b.total,259);assert.equal(b.rows[0].n,88);assert.equal(b.rows.find(r=>r.name==='Unknown type').n,3);
});
