import {harbourZone} from './core.mjs';
const root = 'https://coolcode.ca/ferrycountss/data/';
const routes = {
  halifax: [
    ['Alderney ferry', 'Halifax to Alderney', 'Alderney to Halifax', 'FerryHD', 'FerryDH'],
    ['Woodside ferry', 'Halifax to Woodside', 'Woodside to Halifax', 'FerryHW', 'FerryWH'],
  ],
  vancouver: [['SeaBus', 'Waterfront to Lonsdale Quay', 'Lonsdale Quay to Waterfront', 'Northbound', 'Southbound']],
};
const days = {
  halifax: [['Weekdays', 'work'], ['Saturday', 'sat'], ['Sunday', 'sun']],
  vancouver: [['Weekdays', 'MF'], ['Saturday', 'Sat'], ['Sunday and holidays', 'Sun/Hol']],
};
const sources = {
  halifax: 'https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/Transit_Ferry_Passenger_Counts/FeatureServer/0',
  vancouver: 'https://www.translink.ca/plans-and-projects/strategies-plans-and-guidelines/managing-the-transit-network',
};
const clock = hour => String(hour).padStart(2, '0') + ':00';

export function halifaxHour(cells, direction, day, hour) {
  let boardings = 0, dates = 0;
  for (const [route, , weekday, localHour, total, count] of cells) {
    if (route !== direction || localHour !== hour) continue;
    if (day === 'work' ? weekday > 4 : weekday !== (day === 'sat' ? 5 : 6)) continue;
    if (!Number.isFinite(total) || !Number.isInteger(count) || count <= 0) continue;
    boardings += total;
    dates += count;
  }
  return {mean: dates ? boardings / dates : null, dates};
}

export function vancouverHour(data, period, day, direction, hour) {
  const n = data.entries[period + '|' + day]?.[direction]?.[hour];
  return {mean: Number.isFinite(n) ? n : null, dates: null};
}

async function read(file) {
  const r = await fetch(root + file + '.json', {credentials:'omit', referrerPolicy:'no-referrer', signal:AbortSignal.timeout(15000)});
  if (!r.ok) throw new Error('Ferry Counts unavailable');
  return r.json();
}

async function readSeries(id) {
  if (id === 'vancouver') {
    const data = await read('seabus');
    if (!data.entries || !data.retrieved || !data.edition) throw new Error('Missing SeaBus release');
    return data;
  }
  const [status, cells] = await Promise.all([read('status'), read('profile')]);
  // Each published profile covers complete calendar months. Reject mismatched editions.
  if (!status.start || !status.end || !status.retrieved || !Array.isArray(cells) || !cells.length) throw new Error('Missing Halifax release');
  const months = cells.map(row => row[1]).sort();
  if (months[0] !== status.start.slice(0,7) || months.at(-1) !== status.end.slice(0,7)) throw new Error('Mixed Halifax releases');
  return {...status, cells};
}

export function ferryBoard(rootNode) {
  const fields = Object.fromEntries([...rootNode.querySelectorAll('[data-ferry]')].map(node => [node.dataset.ferry, node]));
  let generation = 0, harbour, data;
  const cache = new Map();
  const initial = new URLSearchParams(location.search);
  let usedPreset = false;
  const num = new Intl.NumberFormat('en-CA', {maximumFractionDigits:1});
  for (let h=0; h<24; h++) fields.hour.add(new Option(clock(h), String(h)));
  function render() {
    if (!data) return;
    const [, outbound, inbound, outKey, inKey] = routes[harbour][Number(fields.route.value)];
    const hour = Number(fields.hour.value), day = fields.day.value;
    if (fields.share) {
      const query = new URLSearchParams({harbour, days: day, hour: String(hour)});
      if (harbour === 'halifax' && fields.route.value === '1') query.set('ferry','woodside');
      if (harbour === 'vancouver') query.set('season',fields.period.value);
      fields.share.href = '?' + query + '#ferry-activity';
      fields.earlier.disabled = hour === 0;
      fields.later.disabled = hour === 23;
    }
    const rows = [[outbound,outKey],[inbound,inKey]].map(([name,key]) => {
      const record = harbour === 'halifax' ? halifaxHour(data.cells,key,day,hour) :
        vancouverHour(data,fields.period.value,day,key,hour);
      const tr = document.createElement('tr');
      const heading = document.createElement('th');
      heading.scope = 'row'; heading.textContent = name; tr.append(heading);
      tr.insertCell().textContent = record.mean === null ? 'No published figure' : num.format(record.mean);
      if (harbour === 'halifax') tr.insertCell().textContent = num.format(record.dates);
      return tr;
    });
    fields.rows.replaceChildren(...rows);
    fields.caption.textContent = 'Average passengers in the hour beginning ' + clock(hour) +
      (harbour === 'halifax' ? ' Atlantic time' : ' Pacific time');
  }
  for (const [button, delta] of [[fields.earlier,-1],[fields.later,1]]) {
    button?.addEventListener('click', () => {
      const next = Number(fields.hour.value) + delta;
      if (next >= 0 && next <= 23) {
        fields.hour.value = String(next);
        render();
      }
    });
  }
  for (const field of ['route','day','period','hour']) fields[field].addEventListener('change',render);
  return async function show(id, force=false) {
    const previous = harbour;
    const token = ++generation;
    harbour = id;
    rootNode.hidden = !Object.hasOwn(routes,id);
    if (rootNode.hidden) return;
    const isHalifax = id === 'halifax';
    const zone = isHalifax ? 'America/Halifax' : 'America/Vancouver';
    fields.guide.href = './passenger-ferries/' + id + '/';
    fields.guide.textContent = (isHalifax ? 'Halifax ferry' : 'Vancouver SeaBus') + ' route guide';
    fields.source.href = sources[id]; fields.source.textContent = isHalifax ? 'Halifax Transit boarding counts' : 'TransLink performance review';
    fields.attribution.hidden = isHalifax;
    const preset = !usedPreset && initial.get('harbour') === id;
    if (id !== previous) {
      fields.route.replaceChildren(...routes[id].map(([name],i) => new Option(name, i)));
      fields.day.replaceChildren(...days[id].map(([label,value]) => new Option(label,value)));
      const now = new Date();
      fields.hour.value = String(Number(new Intl.DateTimeFormat('en-CA', {timeZone:harbourZone(zone,now),hour:'2-digit',hourCycle:'h23'}).format(now)));
    }
    if (preset) {
      if (isHalifax && initial.get('ferry') === 'woodside') fields.route.value = '1';
      if (days[id].some(([,code]) => code === initial.get('days'))) fields.day.value = initial.get('days');
      if (/^(?:[0-9]|1[0-9]|2[0-3])$/.test(initial.get('hour'))) fields.hour.value = initial.get('hour');
    }
    fields.controls.hidden = fields.table.hidden = true;
    fields.period.parentElement.hidden = isHalifax;
    fields.dates.hidden = !isHalifax;
    data = null;
    fields.status.textContent = 'Loading historical passenger figures…';
    let pending = cache.get(id);
    if (!pending || force) {pending = readSeries(id); cache.set(id,pending);}
    try {
      const series = await pending;
      if (token !== generation) return;
      data = series;
      if (isHalifax) {
        fields.status.textContent = 'Halifax Transit · ' + data.start + ' to ' + data.end + ' · retrieved ' + data.retrieved +
          '. Each average uses the dates with reported boardings in that hour and direction.';
      } else {
        const periods = [...new Set(Object.keys(data.entries).map(key => key.split('|').slice(0,2).join('|')))].sort((a,b) => {
          const [ay,as] = a.split('|'), [by,bs] = b.split('|');
          return Number(by)-Number(ay) || as.localeCompare(bs);
        });
        const selected = (preset && initial.get('season')) || fields.period.value;
        fields.period.replaceChildren(...periods.map(value => new Option(value.replace('|',' · '),value)));
        if (periods.includes(selected)) fields.period.value = selected;
        fields.status.textContent = 'TransLink performance review ' + data.edition + ' · retrieved ' + data.retrieved +
          '. TransLink publishes an average for each season, day type, hour and direction.';
      }
      usedPreset = true;
      render(); fields.controls.hidden = fields.table.hidden = false;
    } catch {
      if (cache.get(id) === pending) cache.delete(id);
      if (token === generation) {
        data = null;
        fields.status.textContent = 'The historical passenger data could not be loaded. The route guide and publisher are available below.';
      }
    }
  };
}
