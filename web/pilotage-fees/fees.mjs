// PPA Customer Guides, section B, schedules 2–3 and 6–8, Appendix B.
// One self-propelled ship under 226 m, one launch, up to eight hours.
const editions = new Map([
  ['2026', {
    unit: 6.0979, hour: 306.0717, minimum: 1417,
    rush: new Map([['normal', 0], ['day', 1224], ['night', 2449]]),
    routes: new Map([
      ['vancouver', { station: 'Brotchie Ledge', launch: 578, travel: 733 }],
      ['rupert', { station: 'Triple Island', launch: 3001, travel: 784 }],
    ]),
  }],
  ['2027', {
    unit: 6.2808, hour: 315.25, minimum: 1460,
    rush: new Map([['normal', 0], ['day', 1261], ['night', 2522]]),
    routes: new Map([
      ['vancouver', { station: 'Brotchie Ledge', launch: 595, travel: 755 }],
      ['rupert', { station: 'Triple Island', launch: 3091, travel: 808 }],
    ]),
  }],
]);

// Midnight in coastal British Columbia, independent of the visitor's time zone.
export function defaultEdition(now = Date.now()) {
  return now >= Date.parse('2027-01-01T00:00:00-07:00') ? '2027' : '2026';
}

export function estimate({ edition = '2026', route, length, breadth, draught, minutes, pilots, christmas, notice }) {
  const rates = editions.get(edition);
  if (!rates || !rates.routes.has(route) || !rates.rush.has(notice) || ![1, 2].includes(pilots) ||
      !Number.isInteger(minutes) || minutes < 1 || minutes > 480 ||
      ![length, breadth, draught].every(n => Number.isFinite(n) && n > 0) ||
      length >= 226 || breadth > length || draught > breadth) {
    throw new RangeError('Outside the examples covered by this calculator');
  }
  const { station, launch, travel } = rates.routes.get(route);
  const units = length * breadth * draught / 100;
  const hours = Math.ceil(minutes / 60);
  const day = christmas ? 2 : 1;
  const assignment = units * rates.unit * (pilots === 2 ? 1.8 : 1) * day;
  const watch = hours * rates.hour * pilots * day;
  const minimum = Math.max(0, rates.minimum - assignment - watch);
  const lines = [
    ['Ship size' + (christmas ? ' × 2' : ''), assignment],
    [hours + ' billed h × ' + pilots + (pilots === 1 ? ' pilot' : ' pilots') + (christmas ? ' × 2' : ''), watch],
    ['Minimum adjustment', minimum],
    [station + ' launch', launch],
    ['Boat capital charge', 126],
    ['Pilot travel', travel * pilots],
    ['Technology + administration', 83 + 58],
    ['Short notice', rates.rush.get(notice)],
  ].filter(([, amount]) => amount > 0);
  return { units, hours, lines, subtotal: lines.reduce((sum, [, amount]) => sum + amount, 0) };
}
