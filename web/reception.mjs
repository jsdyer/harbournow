import {csv} from './core.mjs';

export const openWaters = 'Open Waters AIS';
export const odbl = 'https://opendatacommons.org/licenses/odbl/1-0/';
export const sourceNotice = 'https://openwaters.io/ais/faq/license/';
export const credit = 'Contains information from the Open Waters AIS volunteer database, available under the Open Database License (ODbL) 1.0.';

// A collector upgrade may land between two requests, or while an older
// response is still cached. Never assign the new licence to an older response.
export function sameEdition(health, ...documents) {
  return [openWaters, 'AISStream'].includes(health.source) &&
    documents.every(doc => !doc || doc.source === health.source);
}

export function statusAge(health) {
  return Number.isInteger(health.stale_seconds) && health.stale_seconds > 0 ? health.stale_seconds : 900;
}

export function timestamp(value) {
  return typeof value === 'string' ? Date.parse(value) / 1000 : NaN;
}

export function aged(position, limit, now) {
  return !Number.isFinite(position) || position > now + 30 || now - position >= limit;
}

export function selectedShips(rows, limit, now) {
  const latest = new Map();
  for (const row of rows) {
    if (!/^[1-9]\d{8}$/.test(row?.mmsi) || !Number.isFinite(row.lat) ||
        !Number.isFinite(row.lon) || !Number.isFinite(row.position_at) ||
        Math.abs(row.lat) > 90 || Math.abs(row.lon) > 180 || row.position_at > now + 30) continue;
    if (!latest.has(row.mmsi) || row.position_at > latest.get(row.mmsi).position_at) {
      latest.set(row.mmsi, {...row, stale: row.stale !== false || aged(row.position_at, limit, now)});
    }
  }
  return [...latest.values()];
}

export function areaReception(health, id, now) {
  const area = health.coverage?.[id];
  const at = timestamp(area?.last_observation_at);
  if (!area || area.last_observation_at === null) return {state: area ? 'none' : 'unknown'};
  if (!Number.isFinite(at) || at > now + 30) return {state: 'unknown'};
  return {at, state: area.fresh === true && !aged(at, statusAge(health), now) ? 'fresh' : 'older'};
}

export function receiver(value) {
  if (typeof value !== 'string' || !/^(station|udp):[a-zA-Z0-9:.=_+\/-]{1,150}$/.test(value)) return null;
  return value.startsWith('udp:') ? 'Volunteer UDP receiver' : 'Volunteer station';
}

export function canExport(source, events) {
  return source === openWaters && !!events?.length &&
    events.every(e => receiver(e.source) && Number.isFinite(e.time));
}

export function movementCsv(source, events, area, origin) {
  if (!canExport(source, events)) throw new Error('Unverified event source.');
  return csv([['MMSI','Vessel','Observation','UTC time','Harbour','Source','Credit','Source terms','Licence','Harbour Now database'],
    ...events.map(e => [e.mmsi,e.name,e.kind,new Date(e.time * 1000).toISOString(),area,
      e.source,credit,sourceNotice,odbl,origin + '/api/v1/database'])]);
}
