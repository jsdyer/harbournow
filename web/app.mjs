import {showMix,examples} from './type-mix.mjs';
import {buildYear} from './vessel-register/year.mjs';
import {ferryBoard} from './ferries.mjs?v=hours';
import {cruiseBoard} from './schedule.mjs';
import {harbourZone, endpoint, typeName, duration, project, filterShips, segmentTrack} from './core.mjs';
import {areaReception, aged, canExport, movementCsv, odbl, openWaters, receiver, sameEdition, selectedShips, sourceNotice, statusAge, timestamp} from './reception.mjs';
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
let generated='', source='', ageLimit=900;
examples(()=>null);
let showSchedule;
const showFerries = ferryBoard($('ferry-activity'));
const storageKey = 'coolcode:harbournow:api';
let config, harbours = [], base = '', harbour, ships = [], events = null, dailyEvents = [], dailyCounts = {}, selected = null, track = [], zoom = 12, center = [0,0], loaded = false, busy = false, requestGeneration = 0;
function text(tag, content, className) { const el = document.createElement(tag); el.textContent = content; if (className) el.className = className; return el; }
function fmt(stamp, zone=harbour?.timezone) {return new Date(stamp * 1000).toLocaleString(undefined, {timeZone: harbourZone(zone || 'UTC',new Date(stamp*1000)),month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',timeZoneName:'short'});}
function banner(title, message, state='') {const node=$('connection-banner');node.className='notice '+state;node.replaceChildren(text('strong',title),text('p',message));}

function link(title, href) {
  const el=text('a',title);
  el.href=href;
  el.referrerPolicy='no-referrer';
  return el;
}

function credits(source) {
  for(const id of ['map-credit','diary-credit','counts-credit']) {
    const line=$(id);
    line.replaceChildren();
    line.hidden=!source;
    if(!source)continue;
    if(source===openWaters) {
      if(id==='counts-credit') {
        line.append('Vessel counts from ',link('Open Waters AIS · data and licence','#map-credit'),'.');
        continue;
      }
      line.append('Contains information from the ',link('Open Waters AIS volunteer database',sourceNotice),
        ', available under the ',link('Open Database License (ODbL) 1.0',odbl),'. ',
        link('Harbour Now licence',base+'/api/v1/licence'),' · ',link('Database (paginated JSON)',base+'/api/v1/database'));
      if(id==='diary-credit')line.append(' The diary starts with this collector’s Open Waters observations.');
    } else if(source==='AISStream') {
      line.append('Legacy collector · ',link('AISStream','https://aisstream.io/'),'. ');
      if(id==='diary-credit')line.append('CSV export is unavailable for this source.');
      else line.append('The provider announced a December 31, 2026 shutdown.');
    } else {
      line.append('The collector did not identify a supported source. CSV export is unavailable.');
    }
  }
}

function reception(health, now) {
  const list=$('coverage-list');
  list.replaceChildren();
  const enabled=health?.source===openWaters && !!health.coverage;
  $('reception').hidden=!enabled;
  if(!enabled)return;
  let fresh=0;
  for(const h of harbours) {
    const {state,at}=areaReception(health,h.id,now);
    const row=document.createElement('li');
    if(state==='fresh')fresh++;
    const label=state==='fresh'?'Recent':state==='older'?'Older':state==='none'?'No position on record':'Status unavailable';
    const stamp=at?' · '+fmt(at,h.timezone):'';
    row.append(text('strong',h.name),text('span',label+stamp,state));
    list.append(row);
  }
  $('coverage-summary').textContent='Reception by harbour · '+fresh+' of '+harbours.length+' reporting';
  $('coverage-help').textContent='Last position in each area, shown in local time. Recent reports are less than '+
    duration(statusAge(health))+' old. A gap in reception can leave a busy harbour blank.';
}

function serviceStatus(health, now) {
  reception(health,now);
  const area=areaReception(health,harbour.id,now);
  const local=ships.reduce((latest,s)=>Math.max(latest,s.position_at),area.at || 0);
  const last=local?'Last local position '+fmt(local)+'. ':'No local position on record. ';
  const hasRecent=ships.some(s=>!s.stale);
  const global=timestamp(health.last_observation_at);
  const provider=health.source===openWaters?openWaters:health.source==='AISStream'?'AISStream':'Collector';
  const connected=health.feed?.state==='connected' && (health.source!==openWaters || health.feed?.subscribed===true);
  if(health.feed?.state==='offline') {
    banner('Collector offline',provider+' · '+last+'Live collection is disabled on this server.','stale');
  } else if(health.configured===false) {
    banner('Collector setup incomplete',provider+' is not configured on this server. '+last,'stale');
  } else if(!health.observations_fresh || aged(global,statusAge(health),now)) {
    const state=connected?'The connection is open, but the collector has no recent position reports. ':
      health.feed?.reason_code==='subscription_rejected'?'The provider declined this area subscription. ':
      health.feed?.reason_code==='silent_feed'?'The stream went quiet. The collector is reconnecting. ':
      'The collector is waiting for a fresh connection. ';
    banner('Waiting for fresh observations',provider+' · '+state+harbour.name+' · '+last+'Gaps can hide active vessels.','stale');
  } else if(!hasRecent) {
    banner('No recent positions in '+harbour.name,provider+' · '+last+'Reception varies by area. A quiet map does not mean an empty harbour.','stale');
  } else if(!connected) {
    banner('Stream reconnecting',provider+' · '+harbour.name+' · '+last+'Recent reports remain visible while the collector reconnects.','stale');
  } else {
    banner('Observations connected',provider+' · '+harbour.name+' · '+last,'live');
  }
}

function noPositions() {
  if(!ships.length)return 'No positions available here. Reception can vary by harbour.';
  if(!$('stale').checked && !ships.some(s=>!s.stale))return 'No recent reports here. Select “Show older positions” to inspect earlier sightings.';
  return 'No vessels match. Check the filters or include older positions.';
}

async function get(path, signal) { const r = await fetch(base + '/api/v1/' + path, {signal, credentials:'omit', cache:'no-store', referrerPolicy:'no-referrer'}); if (!r.ok) throw new Error(`The collector returned HTTP ${r.status}.`); const json=await r.json();if(!json || typeof json!=='object') throw new Error('The collector response was not valid.'); return json; }
function places(){
  const choices=config.views?.[harbour.id];
  return Array.isArray(choices)?choices:[];
}
function resetView(){
  const place=places().find(v=>v.id===$('map-view').value)||harbour;
  zoom=place.zoom;center=project(...place.center,zoom);renderMap();
}
function loadViews(){
  const select=$('map-view'), params=new URLSearchParams(location.search);
  select.replaceChildren(new Option('Whole harbour',''));
  for(const place of places())select.add(new Option(place.name,place.id));
  select.parentElement.hidden=!places().length;
  if(params.get('harbour')===harbour.id && places().some(v=>v.id===params.get('view')))select.value=params.get('view');
  resetView();
}
$('map-view').addEventListener('change',()=>{
  const url=new URL(location.href),view=$('map-view').value;
  url.searchParams.set('harbour',harbour.id);
  if(view)url.searchParams.set('view',view);else url.searchParams.delete('view');
  history.replaceState(null,'',url);resetView();
});
function renderMap(){
  if(!harbour) return;
  const map=$('map'), w=map.clientWidth, h=map.clientHeight;
  const x0=center[0]-w/2,y0=center[1]-h/2;
  $('tiles').replaceChildren();
  for(let x=Math.floor(x0/256);x<=Math.floor((x0+w)/256);x++)for(let y=Math.floor(y0/256);y<=Math.floor((y0+h)/256);y++){
    if(y<0||y>=2**zoom) continue;
    const image=document.createElement('img');image.alt='';image.draggable=false;image.src=config.map_tiles.replace('{z}',zoom).replace('{x}',((x%2**zoom)+2**zoom)%2**zoom).replace('{y}',y);image.style.left=(x*256-x0)+'px';image.style.top=(y*256-y0)+'px';$('tiles').append(image);
  }
  const svg=$('overlay');svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.replaceChildren();
  const p=([lat,lon])=>{const [x,y]=project(lat,lon,zoom);return[x-x0,y-y0];};
  for(const [points,color,opacity] of [[harbour.boundary,'#123e4b',0],[harbour.anchorage,'#b57612',.1]]){
    if(!points.length)continue;
    const el=document.createElementNS(NS,'polygon');el.setAttribute('points',points.map(p).map(v=>v.join(',')).join(' '));el.setAttribute('fill',color);el.setAttribute('fill-opacity',opacity);el.setAttribute('stroke',color);el.setAttribute('stroke-width','1.5');el.setAttribute('stroke-dasharray','5 5');svg.append(el);
  }
  for(const segment of segmentTrack(track)){
    if(segment.length<2)continue;
    const line=document.createElementNS(NS,'polyline');line.setAttribute('points',segment.map(v=>p([v.lat,v.lon]).join(',')).join(' '));line.setAttribute('fill','none');line.setAttribute('stroke','#153e8b');line.setAttribute('stroke-width','3');svg.append(line);
  }
  const filtered=visibleShips();let pins=0;
  for(const ship of filtered){
    const [x,y]=p([ship.lat,ship.lon]);if(x<0||y<0||x>w||y>h)continue;
    pins++;
    const marker=document.createElementNS(NS,'path');marker.setAttribute('d','M0 -10 L7 8 L0 5 L-7 8 Z');marker.setAttribute('transform',`translate(${x} ${y}) rotate(${ship.heading??ship.course??0})`);marker.setAttribute('fill',ship.stale?'#6d7a7d':ship.state?.anchored?'#b87b19':'#007d84');marker.setAttribute('class','vessel');marker.setAttribute('tabindex','0');marker.setAttribute('role','button');marker.setAttribute('aria-label',ship.name||ship.mmsi);marker.addEventListener('click',()=>selectShip(ship));marker.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();selectShip(ship);}});if(ship.mmsi===selected)marker.setAttribute('stroke-width','4');const title=document.createElementNS(NS,'title');title.textContent=`${ship.name||ship.mmsi} · ${typeName(ship.ship_type)}`;marker.append(title);svg.append(marker);
  }
  $('in-view').textContent=(loaded?`${pins} of ${filtered.length} matching vessels on the map. `:'')+'The list and totals cover the whole harbour area, including approaches.';
  $('map-empty').hidden=loaded&&pins>0;
  $('map-empty').textContent=!base?'Connect a collector to see observed vessels.':!loaded?'Waiting for observations.':filtered.length?'No matching positions here. Zoom out or choose Whole harbour.':noPositions();
}
function visibleShips(){return filterShips(ships,$('search').value,$('type').value,$('stale').checked);}
function renderShips(){
  const shown=visibleShips();
  $('clear-filters').hidden=!($('type').value || $('search').value || $('stale').checked);
  $('show-list').textContent=loaded?'View list ('+shown.length+') ↓':'View list ↓';
  const locate=$('locate');
  if(locate)locate.disabled=!shown.some(s=>s.mmsi===selected);
  $('filtered-count').textContent=`${shown.length} shown`;$('vessels').replaceChildren();
  if(loaded){
    const older=shown.filter(s=>s.stale).length;
    showMix(shown.map(s=>s.ship_type),null,harbour.name+' · Snapshot '+generated+'. One count per vessel identifier in the filtered list, including unknown types. '+older+' older positions included. Bars show shares of the list.');
  }else{
    $('mix-live').replaceChildren();$('mix-caption').textContent='Counts appear when the collector supplies vessel positions.';
  }
  if(!shown.length)$('vessels').append(text('p',loaded?noPositions():'No observations loaded.','empty'));
  for(const ship of shown){
    const row=text('button','','vessel-row'+(ship.mmsi===selected?' selected':''));row.type='button';row.append(text('strong',ship.name||`MMSI ${ship.mmsi}`),text('span',`${typeName(ship.ship_type)} · ${ship.speed==null?'speed unknown':ship.speed.toFixed(1)+' kn'}`),text('span',`${ship.stale?'Older position · ':''}${duration(Date.now()/1000-ship.position_at)} ago`));if(ship.state?.anchored&&!ship.stale)row.append(text('span',`At anchor · ${duration(Date.now()/1000-ship.state.anchor_since)} observed`,'anchor'));row.addEventListener('click',()=>selectShip(ship));$('vessels').append(row);
  }
  $('count').textContent=loaded?ships.filter(s=>!s.stale).length:'—';$('anchor-count').parentElement.hidden=!harbour?.anchorage?.length;$('anchor-count').textContent=loaded&&harbour?.anchorage?.length?ships.filter(s=>!s.stale&&s.state?.anchored).length:'—';$('entry-count').textContent=loaded?(dailyCounts.entry||0):'—';$('exit-count').textContent=loaded?(dailyCounts.exit||0):'—';renderMap();
}
let registryPromise;
async function addRegistry(ship,detail) {
  if (!/^[1-9]\d{6}$/.test(String(ship.imo??''))) return;
  registryPromise ??= fetch('./vessel-register/imo.json').then(r=>{if(!r.ok)throw Error();return r.json();}).catch(()=>{registryPromise=null;return null;});
  const record=(await registryPromise)?.[ship.imo];
  if (!record || selected!==ship.mmsi) return;
  const box=document.createElement('section'), a=text('a','Transport Canada registration record');
  a.href='./vessel-register/?'+new URLSearchParams({field:'official',q:record[2]});
  box.append(text('h3','Canadian vessel registry'),text('p',[record[0],'Official number '+record[2],'Matched IMO '+record[3],buildYear(record[4])&&'Built '+buildYear(record[4]),record[5]&&'Port of registry '+record[5],record[6]&&'Gross tonnage '+record[6]].filter(Boolean).join(' · ')),a);detail.append(box);
}
async function selectShip(ship){
  selected=ship.mmsi;track=[];renderShips();$('detail').hidden=false;const detail=$('detail');detail.replaceChildren(text('h2',ship.name||`Vessel ${ship.mmsi}`));
  const pairs=[['MMSI',ship.mmsi],['Type',typeName(ship.ship_type)],['Speed',ship.speed==null?'Unavailable':ship.speed.toFixed(1)+' knots'],['Course',ship.course==null?'Unavailable':ship.course.toFixed(1)+'°'],['Position observed',fmt(ship.position_at)],['Reported destination',ship.destination||'Not received'],['Callsign',ship.callsign||'Not received'],['Position',`${ship.lat.toFixed(5)}, ${ship.lon.toFixed(5)}`]];
  if(source===openWaters) pairs.push(['Position source',receiver(ship.source)||openWaters]);
  const dl=document.createElement('dl');for(const [name,value] of pairs){const item=document.createElement('div');item.append(text('dt',name),text('dd',value));dl.append(item);}detail.append(dl,text('p',ship.state?.anchored?`Observed at anchor since ${fmt(ship.state.anchor_since)}. This timer describes continuous observations, not the vessel’s full visit.`:'Select a vessel to see up to 24 hours of recorded track. Lines are broken across observation gaps.','caption'));
  const actions=text('div',null,'ship-actions');
  const locate=text('button','Centre on map');
  locate.type='button';
  locate.id='locate';
  locate.addEventListener('click',()=>{
    // Follow the newest matching point, even if the list refreshed after selection.
    const visible=visibleShips().find(s=>s.mmsi===selected);
    if(!visible)return;
    zoom=Math.max(zoom,14);
    center=project(visible.lat,visible.lon,zoom);
    renderMap();
    $('map-title').focus({preventScroll:true});
    $('map-title').scrollIntoView({block:'start'});
  });
  actions.append(locate,link('Vessel list','#vessel-title'),link('Change filters','#filters'));
  detail.append(actions);
  detail.focus({preventScroll:true});
  detail.scrollIntoView({block:'nearest'});
  void addRegistry(ship,detail);
  const generation=requestGeneration;
  try{const result=await get(`track?mmsi=${ship.mmsi}`,AbortSignal.timeout(10000));if(selected===ship.mmsi&&generation===requestGeneration){if(result.source!==source)throw new Error('Source changed');track=Array.isArray(result.track)?result.track:[];renderMap();detail.append(text('p',`${track.length} recorded track points in the past 24 hours.`,'caption'));}}catch{if(generation===requestGeneration)detail.append(text('p','Track could not be loaded. The last vessel details remain available.','caption'));}
}
function renderEvents(){
  const body=$('events');body.replaceChildren();const names={entry:'Observed entry',exit:'Observed exit',anchor_observed:'Anchoring observed',anchor_ended:'Anchoring ended'};
  $('export').disabled=!canExport(source,events);
  if(events===null){const row=document.createElement('tr'),cell=text('td','No movement history loaded for this period.');cell.colSpan=3;row.append(cell);body.append(row);return;}
  if(!events.length){const row=document.createElement('tr'),cell=text('td',loaded?'No recorded movements for this period.':'No movement history loaded.');cell.colSpan=3;row.append(cell);body.append(row);}
  for(const event of events){const row=document.createElement('tr');row.append(text('td',event.name||event.mmsi),text('td',names[event.kind]||event.kind),text('td',fmt(event.time)));body.append(row);}
}
async function refresh(){
  if(!base){$('connection-error').textContent='Add your HTTPS collector address below to load observations.';document.querySelector('.settings').open=true;return;}
  if(busy)return;busy=true;$('refresh').disabled=true;const generation=requestGeneration,hours=$('period').value;
  const current=()=>generation===requestGeneration&&hours===$('period').value;
  try{
    const signal=AbortSignal.timeout(15000),id=encodeURIComponent(harbour.id);
    const [health, snapshot, movements, day]=await Promise.all([get('health',signal),get(`ships?harbour=${id}`,signal),get(`events?harbour=${id}&hours=${hours}`,signal),hours==='24'?Promise.resolve(null):get(`events?harbour=${id}&hours=24`,signal)]);
    if(!current())return;
    if(!Array.isArray(snapshot.ships)||!Array.isArray(movements.events))throw new Error('The server did not return Harbour Now observations.');
    if(!sameEdition(health,snapshot,movements,day)) throw new Error('The data source changed during the check. Refresh to try again.');
    generated=Number.isFinite(Date.parse(snapshot.generated_at))?new Date(snapshot.generated_at).toISOString().slice(0,19).replace('T',' ')+' UTC':'time unavailable';
    const now=Date.now()/1000;
    if(health.source!==source){
      track=[];selected=null;$('detail').hidden=true;
    }
    source=health.source;
    credits(source);
    ageLimit=statusAge(health);
    ships=selectedShips(snapshot.ships,ageLimit,now);
    events=movements.events;dailyEvents=day?day.events:events;dailyCounts=(day||movements).counts||{};loaded=true;
    const previous=$('type').value;$('type').replaceChildren(new Option('All types',''));for(const type of [...new Set(ships.map(s=>typeName(s.ship_type)))].sort())$('type').add(new Option(type,type));$('type').value=previous;if($('type').selectedIndex<0)$('type').selectedIndex=0;
    serviceStatus(health,now);
    renderShips();renderEvents();$('connection-error').textContent='';
  }catch(error){if(current()){banner('Collector unavailable',`${error.name==='TimeoutError'?'The request timed out.':error.message} ${loaded?'Previously loaded observations remain visible with their original times.':'Check the HTTPS address and the server’s allowed origins.'}`,'stale');reception(null);ships=selectedShips(ships,ageLimit,Date.now()/1000);renderShips();}}
  finally{busy=false;$('refresh').disabled=false;if(!current()&&base)queueMicrotask(refresh);}
}
async function connect(value,remember){
  const candidate=endpoint(value);if(!candidate)throw new Error('Enter a collector address.');base=candidate;source='';credits('');reception(null);requestGeneration++;loaded=false;ships=[];events=null;dailyEvents=[];track=[];selected=null;$('detail').hidden=true;
  renderShips();renderEvents();
  banner('Connecting to the collector','Checking for vessel observations. Ferry counts and cruise schedules load separately.');
  const generation=requestGeneration;
  let result;
  try{result=await get('harbours',AbortSignal.timeout(12000));}
  catch(error){if(generation!==requestGeneration)return;throw error;}
  if(generation!==requestGeneration)return;if(!Array.isArray(result.harbours)||!result.harbours.length)throw new Error('This server does not expose a Harbour Now harbour list.');
  for(const option of $('period').options)option.disabled=Number(option.value)>Number(result.retention_days||30)*24;
  if($('period').selectedOptions[0]?.disabled)$('period').value='24';
  harbours=result.harbours;const previous=harbour?.id;$('harbour').replaceChildren();for(const h of harbours)$('harbour').add(new Option(h.name,h.id));harbour=harbours.find(h=>h.id===new URLSearchParams(location.search).get('harbour'))||harbours.find(h=>h.id===previous)||harbours[0];$('harbour').value=harbour.id;
  const requested=new URLSearchParams(location.search).get('harbour');
  $('area-warning').hidden=!requested||requested===harbour.id;
  $('area-warning').textContent='This collector does not cover the requested harbour. Showing '+harbour.name+' instead.';
  if(harbour.id!==previous){void showSchedule(harbour.id);void showFerries(harbour.id);}$('boundary-note').textContent=harbour.boundary_note;loadViews();
  if(remember){try{localStorage.setItem(storageKey,base);}catch{}}else{try{localStorage.removeItem(storageKey);}catch{}}
  $('endpoint').value=base;await refresh();
}
$('connection-form').addEventListener('submit',async e=>{e.preventDefault();try{await connect($('endpoint').value,$('remember').checked);}catch(error){$('connection-error').textContent=error.message;banner('Unable to connect',error.message,'stale');}});
$('disconnect').addEventListener('click',()=>{try{localStorage.removeItem(storageKey);}catch{}base='';source='';credits('');reception(null);requestGeneration++;loaded=false;ships=[];events=null;dailyEvents=[];track=[];selected=null;$('endpoint').value='';$('remember').checked=false;$('detail').hidden=true;banner('Collector not connected','Connect an HTTPS Harbour Now collector to see observations. No example ships are shown as live data.');renderShips();renderEvents();});
$('harbour').addEventListener('change',()=>{$('area-warning').hidden=true;requestGeneration++;harbour=harbours.find(h=>h.id===$('harbour').value);const url=new URL(location.href);url.searchParams.set('harbour',harbour.id);url.searchParams.delete('view');history.replaceState(null,'',url);void showSchedule(harbour.id);void showFerries(harbour.id);ships=[];events=null;dailyEvents=[];track=[];selected=null;loaded=false;$('detail').hidden=true;$('boundary-note').textContent=harbour.boundary_note;loadViews();renderShips();renderEvents();if(base){banner('Checking '+harbour.name,'Loading positions and movement history.');refresh();}});
$('clear-filters').addEventListener('click',()=>{
  $('search').value='';
  $('type').value='';
  $('stale').checked=false;
  renderShips();
  $('search').focus();
});
for(const id of ['search','type','stale'])$(id).addEventListener(id==='search'?'input':'change',renderShips);
$('refresh').addEventListener('click',()=>{if(harbour){void showSchedule(harbour.id,true);void showFerries(harbour.id,true);}refresh();});$('period').addEventListener('change',()=>{
  // Keep the independent 24-hour counters. Only the selected diary and CSV expire.
  events=null;
  renderEvents();
  if(base)refresh();
});$('recenter').addEventListener('click',resetView);
for(const [id,delta]of [['zoom-in',1],['zoom-out',-1]])$(id).addEventListener('click',()=>{const next=Math.max(9,Math.min(16,zoom+delta));center=center.map(v=>v*2**(next-zoom));zoom=next;renderMap();});
let drag=null;$('map').addEventListener('pointerdown',e=>{if(e.target.closest('a')||e.target.classList?.contains('vessel'))return;drag={x:e.clientX,y:e.clientY,center:[...center]};$('map').setPointerCapture(e.pointerId);});$('map').addEventListener('pointermove',e=>{if(drag){center=[drag.center[0]-e.clientX+drag.x,drag.center[1]-e.clientY+drag.y];renderMap();}});$('map').addEventListener('pointerup',()=>{drag=null;});$('map').addEventListener('pointercancel',()=>{drag=null;});
$('export').addEventListener('click',()=>{
  if(!canExport(source,events))return;
  const data=movementCsv(source,events,harbour.name,base);
  const url=URL.createObjectURL(new Blob([data],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a');
  a.href=url;a.download=`harbournow-${harbour.id}-movements.csv`;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
});
new ResizeObserver(()=>renderMap()).observe($('map'));
try{
  [config,{harbours}]=await Promise.all([fetch('config.json').then(r=>r.json()),fetch('harbours.json').then(r=>r.json())]);
  showSchedule=cruiseBoard($('cruise-calls'),config.cruise_ports||{});
  const requested=new URLSearchParams(location.search).get('harbour');
  harbour=harbours.find(h=>h.id===requested)||harbours.find(h=>h.id===config.default_harbour)||harbours[0];
  void showSchedule(harbour.id);
  void showFerries(harbour.id);
  setInterval(()=>{if(!document.hidden)void showSchedule(harbour.id);},15*60*1000);
 $('harbour').replaceChildren();for(const h of harbours)$('harbour').add(new Option(h.name,h.id));$('harbour').value=harbour.id;$('boundary-note').textContent=harbour.boundary_note;loadViews();
  let saved='';try{saved=localStorage.getItem(storageKey)||'';}catch{}
  if(saved||config.api_base){
    $('remember').checked=Boolean(saved);
    try{await connect(saved||config.api_base,Boolean(saved));}
    catch(error){banner('Collector unavailable',error.message+' Cruise schedules load separately.','stale');}
  }
  else if(location.hostname!=='coolcode.ca'&&location.hostname!=='jsdyer.github.io'&&location.pathname==='/'){
    // The same Docker service also serves the frontend; an unavailable route stays offline.
    try{await connect(location.origin,false);}catch{base='';banner('Collector not connected','Connect a collector to see observations.');renderShips();}
  }
  else {banner('Collector not connected','Connect a collector to see observations. Ferry counts and cruise schedules load separately.');renderShips();}
  setInterval(()=>{if(base&&!document.hidden)refresh();},Math.max(30,config.refresh_seconds)*1000);
}catch(error){banner('Configuration could not be loaded',error.message,'stale');}
