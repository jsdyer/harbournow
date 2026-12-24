import { defaultEdition, estimate } from './fees.mjs';
const form = document.querySelector('form');
const fields = form.elements;
const edition = defaultEdition();
for (const option of fields.edition.options) option.defaultSelected = option.value === edition;
const total = document.querySelector('#total');
const note = document.querySelector('#note');
const rows = document.querySelector('#rows');
const dollars = new Intl.NumberFormat('en-CA', {style: 'currency', currency: 'CAD'});

function render() {
  rows.replaceChildren();
  const values = Object.fromEntries(new FormData(form));
  for (const key of ['length', 'breadth', 'draught', 'minutes', 'pilots']) values[key] = Number(values[key]);
  values.christmas = fields.christmas.checked;
  fields.breadth.setCustomValidity(values.breadth > values.length ? 'Keep breadth within ship length.' : '');
  fields.draught.setCustomValidity(values.draught > values.breadth ? 'Keep draught within breadth for these examples.' : '');
  const invalid = form.querySelector(':invalid');
  if (invalid) {
    total.textContent = 'Check inputs';
    note.textContent = invalid.labels[0].textContent.trim() + ' — ' + invalid.validationMessage;
    return;
  }
  const result = estimate(values);
  total.textContent = dollars.format(result.subtotal);
  note.textContent = values.edition + ' rates · ' + result.units.toLocaleString('en-CA', {maximumFractionDigits: 4}) +
    ' pilotage units · ' + Math.floor(values.minutes / 60) + ' h ' + values.minutes % 60 +
    ' min of service. ' + (result.hours < 8 ? 'The next billed hour starts at ' + result.hours + ' h 1 min.' : 'Eight billed hours is the limit here.');
  for (const [label, amount] of result.lines) {
    const row = document.createElement('li');
    const name = document.createElement('span');
    const cost = document.createElement('strong');
    name.textContent = label;
    cost.textContent = dollars.format(amount);
    row.style.setProperty('--share', (100 * amount / result.subtotal) + '%');
    row.append(name, cost);
    rows.append(row);
  }
}
form.addEventListener('input', render);
form.addEventListener('reset', () => requestAnimationFrame(render));
form.addEventListener('submit', event => event.preventDefault());
window.addEventListener('pageshow', render);
render();
