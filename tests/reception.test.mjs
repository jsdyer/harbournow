import test from 'node:test';
import assert from 'node:assert/strict';
import {areaReception,canExport,movementCsv,openWaters,selectedShips,sameEdition,statusAge,sourceNotice,odbl} from '../web/reception.mjs';

const now=1789000000;
const date=age=>new Date((now-age)*1000).toISOString();
const area=(age,fresh)=>({last_observation_at:date(age),fresh});

test('local reception and connection status are independent',()=>{
  const health={observations_fresh:true,stale_seconds:420,coverage:{
    a:area(0,true),b:area(420,true),c:area(12,false),d:{last_observation_at:null,fresh:false},e:area(-35,true)
  }};
  assert.equal(statusAge(health),420);
  assert.equal(statusAge({}),900);
  assert.deepEqual(['a','b','c','d','e','f'].map(id=>areaReception(health,id,now).state),
    ['fresh','older','older','none','unknown','unknown']);
});

test('age retained ships at the configured threshold without reviving server-stale rows',()=>{
  const ship={mmsi:'123456789',lat:44,lon:-63,position_at:now,stale:false};
  const row=age=>({...ship,position_at:now-age});
  const list=selectedShips([row(200),row(100),row(-55),{...ship,lon:999}],420,now);
  assert.equal(list.length,1);
  assert.equal(list[0].position_at,now-100);
  assert.equal(list[0].stale,false);
  assert.equal(selectedShips(list,420,now+325)[0].stale,true);
  assert.equal(selectedShips([{...ship,stale:true}],420,now)[0].stale,true);
});

test('previous collector, absent sources and mixed provider windows cannot use the volunteer licence',()=>{
  const ok={source:openWaters},old={source:'AISStream'};
  assert.equal(sameEdition(ok,ok,ok,null),true);
  assert.equal(sameEdition({},{},{}),false);
  assert.equal(sameEdition(ok,ok,old),false);
  assert.equal(sameEdition(ok,ok,{}),false);
  const e={time:now,source:'station:demo'};
  assert.equal(canExport(old.source,[e]),false);
  for(const source of ['aishub','aisstream','other','station:',null,undefined]) {
    const rows=[e, {...e,source}];
    assert.equal(canExport(openWaters,rows),false);
    assert.throws(()=>movementCsv(openWaters,rows,'Halifax','https://example.test'));
  }
});

test('each row contains the source identifier and machine-readable database link',()=>{
  const e={time:now,mmsi:'123456789',name:'=TEST',kind:'entry',source:'station:demo'};
  const output=movementCsv(openWaters,[e,{...e,source:'udp:second'}],'Halifax','https://example.test');
  const [head,...rows]=output.split('\r\n');
  assert.equal(rows.length,2);
  assert.match(head,/Source/);
  assert.match(rows[0],/station:demo/);
  assert.match(rows[1],/udp:second/);
  for(const row of rows){
    assert.match(row,/"'=TEST"/);
    for(const text of [odbl,sourceNotice,'Open Waters AIS volunteer database','https://example.test/api/v1/database'])assert.ok(row.includes(text));
  }
});
