// Keep raw register fields in both downloads. Only display a recognizable year.
export function buildYear(raw) {
  return /^([12]\d{3})(?:0\d|1[0-2])?$/.exec(String(raw))?.[1] || '';
}
