// PPA Customer Guide effective April 1, 2026, section B and Appendix B.
// One self-propelled ship under 226 m, one launch, up to eight hours.
const routes = new Map([
  ['vancouver', { station: 'Brotchie Ledge', launch: 578, travel: 733 }],
  ['rupert', { station: 'Triple Island', launch: 3001, travel: 784 }],
]);
const rush = new Map([['normal', 0], ['day', 1224], ['night', 2449]]);

export function estimate({ route, length, breadth, draught, minutes, pilots, christmas, notice }) {
  if (!routes.has(route) || !rush.has(notice) || ![1, 2].includes(pilots) ||
      !Number.isInteger(minutes) || minutes < 1 || minutes > 480 ||
      ![length, breadth, draught].every(n => Number.isFinite(n) && n > 0) ||
      length >= 226 || breadth > length || draught > breadth) {
    throw new RangeError('Outside the examples covered by this calculator');
  }
  const { station, launch, travel } = routes.get(route);
  const units = length * breadth * draught / 100;
  const hours = Math.ceil(minutes / 60);
  const day = christmas ? 2 : 1;
  const assignment = units * 6.0979 * (pilots === 2 ? 1.8 : 1) * day;
  const watch = hours * 306.0717 * pilots * day;
  const minimum = Math.max(0, 1417 - assignment - watch);
  const lines = [
    ['Ship size' + (christmas ? ' × 2' : ''), assignment],
    [hours + ' billed h × ' + pilots + (pilots === 1 ? ' pilot' : ' pilots') + (christmas ? ' × 2' : ''), watch],
    ['Minimum adjustment', minimum],
    [station + ' launch', launch],
    ['Boat capital charge', 126],
    ['Pilot travel', travel * pilots],
    ['Technology + administration', 83 + 58],
    ['Short notice', rush.get(notice)],
  ].filter(([, amount]) => amount > 0);
  return { units, hours, lines, subtotal: lines.reduce((sum, [, amount]) => sum + amount, 0) };
}
