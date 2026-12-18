import {harbourZone} from './core.mjs';
const PORT_WINDOW = 'https://coolcode.ca/portwindow/';
const DAY = 24 * 60 * 60 * 1000;

function localDate(now, timezone) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: harbourZone(timezone, now), year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(now);
  const fields = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return [fields.year, fields.month, fields.day].join('-');
}

export function nextCalls(schedule, now = new Date(), limit = 5) {
  const today = localDate(now, schedule.timezone);
  return schedule.calls.filter(call => call.date >= today &&
    (!call.departure_at || Date.parse(call.departure_at) > now.getTime()))
    .sort((a, b) => a.date.localeCompare(b.date) ||
      (a.arrival || '99:99').localeCompare(b.arrival || '99:99') || a.ship.localeCompare(b.ship))
    .slice(0, limit);
}

function day(value) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'UTC', year: 'numeric', month: 'short', day: 'numeric',
  }).format(new Date(value + 'T12:00:00Z'));
}

function localStamp(value, zone) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: harbourZone(zone, new Date(value)), year: 'numeric', month: 'short', day: 'numeric',
    hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
  }).format(new Date(value));
}

function sourceResult(schedule) {
  // Older Port Window files have no check_outcome. Never infer a pending
  // release from an absent table or from a notice that predates a failure.
  let text = '';
  const outcome = schedule.check_outcome;
  if (schedule.status === 'pending' || outcome === 'pending') {
    const note = typeof schedule.message === 'string' ? schedule.message.trim() : '';
    return note ? 'The port’s release notice reads “' + note + '”.' :
      'The publisher has yet to release its schedule.';
  }
  if (outcome === 'policy') text = 'The automated access check stopped before the schedule download.';
  if (outcome === 'download') text = 'Port Window could not download the source.';
  if (outcome === 'validation') text = 'The downloaded schedule did not pass the checks for a complete table.';
  if (typeof schedule.previous_notice === 'string' && schedule.previous_notice.trim() &&
      Number.isFinite(Date.parse(schedule.availability_checked_at))) {
    text += ' The previous notice, checked ' + localStamp(schedule.availability_checked_at, schedule.timezone) +
      ', said “' + schedule.previous_notice.trim() + '”.';
  }
  return text.trim();
}

export function coverageText(schedule, now = new Date()) {
  const result = sourceResult(schedule);
  const attempt = schedule.attempted_at ? ' Last lookup: ' +
    localStamp(schedule.attempted_at, schedule.timezone) + '.' : '';
  if (!schedule.checked_at) {
    if (schedule.status === 'pending') return result + attempt;
    return 'Port Window has no verified call table for this harbour. ' +
      (result ? result + ' ' : '') + 'The number of scheduled calls is unknown. Open the official schedule below.' + attempt;
  }
  let note = schedule.season + ' schedule · ' + schedule.count + ' published calls. Last successful source check: ' +
    localStamp(schedule.checked_at, schedule.timezone) + '.';
  if (schedule.status === 'retained') {
    if (schedule.check_outcome !== 'pending') note += ' The latest source check failed.';
    if (result) note += ' ' + result;
    note += ' The earlier schedule is shown.' + attempt;
  } else if (now - Date.parse(schedule.checked_at) > 3 * DAY) note += ' This schedule was checked more than three days ago.';
  return note;
}

function link(label, url) {
  const a = document.createElement('a');
  a.textContent = label;
  a.href = url;
  return a;
}

export function cruiseBoard(root, ports) {
  const cache = new Map();
  let active = 0;
  const title = root.querySelector('h2');
  const status = root.querySelector('[data-schedule-status]');
  const rows = root.querySelector('tbody');
  const table = root.querySelector('.table-scroll');
  const links = root.querySelector('nav');

  async function show(harbourId, force = false) {
    const request = ++active;
    const port = Object.hasOwn(ports, harbourId) ? ports[harbourId] : null;
    root.hidden = !port;
    if (!port) return;
    title.textContent = port.name + ' scheduled cruise calls';
    rows.replaceChildren();
    table.hidden = true;
    links.replaceChildren(
      link('Full cruise schedule in Port Window', PORT_WINDOW + '?port=' + encodeURIComponent(port.code)),
      link(port.publisher, port.source),
      link(port.cargo_label, port.cargo_url),
    );
    status.textContent = 'Loading published cruise calls…';
    let record = cache.get(port.code);
    if (!record || (force && !record.pending) || Date.now() - record.started > 15 * 60 * 1000) {
      record = {started: Date.now(), pending: true};
      record.promise = fetch(PORT_WINDOW + 'data/ports/' + encodeURIComponent(port.code) + '.json', {
        credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-cache', signal: AbortSignal.timeout(15000),
      }).then(async response => {
        if (!response.ok) throw new Error('schedule unavailable');
        const data = await response.json();
        if (data.code !== port.code || !Array.isArray(data.calls) || data.count !== data.calls.length) {
          throw new Error('invalid port schedule');
        }
        return data;
      }).finally(() => { record.pending = false; });
      cache.set(port.code, record);
    }
    try {
      const schedule = await record.promise;
      if (request !== active) return;
      const now = new Date();
      const calls = nextCalls(schedule, now);
      let message = coverageText(schedule, now);
      if (schedule.checked_at && !calls.length) {
        message += ' No later calls appear in this saved schedule. Check the publisher for a newer season.';
      }
      status.textContent = message;
      for (const call of calls) {
        const row = rows.insertRow();
        for (const value of [day(call.date), call.ship, call.arrival || 'Unpublished', call.departure || 'Unpublished']) {
          row.insertCell().textContent = value;
        }
      }
      table.hidden = !calls.length;
    } catch {
      if (cache.get(port.code) === record) cache.delete(port.code);
      if (request !== active) return;
      status.textContent = 'The saved cruise schedule could not be loaded. Use the publisher links below or refresh to try again.';
    }
  }
  return show;
}
