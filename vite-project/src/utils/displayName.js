// Names from Tally often arrive in ALL CAPS ("MANAL PHARMA CARE"). For display
// only, show them in normal case ("Manal Pharma Care"); the data, search and
// exports keep the original. Names that already use lower case are left alone.
const KEEP = new Set(['LLP', 'ENT', 'ICU', 'OPD', 'HUF', 'LLC', 'PVT.', 'II', 'III', 'IV', 'MD', 'MS', 'MBBS', 'BAMS', 'BHMS', 'ENT.', 'GST']);
const NICE = { PVT: 'Pvt', LTD: 'Ltd', DR: 'Dr', 'DR.': 'Dr.', AND: 'and', OF: 'of' };

function word(w, first) {
  if (!/[A-Z]/.test(w)) return w;                       // numbers, symbols
  const bare = w.replace(/^[("'[]+|[)"'\],.:;]+$/g, '');
  if (KEEP.has(bare) || KEEP.has(w)) return w;
  if (NICE[bare] && !(first && (bare === 'AND' || bare === 'OF'))) return w.replace(bare, NICE[bare]);
  if (/\d/.test(bare)) return w;                         // codes like A000628
  return w.toLowerCase().replace(/(^|[(\-'"/&.])([a-z])/g, (_m, p, c) => p + c.toUpperCase());
}

export function nice(name) {
  if (typeof name !== 'string' || !name) return name;
  const letters = name.replace(/[^A-Za-z]/g, '');
  if (letters.length < 4 || letters !== letters.toUpperCase()) return name;
  return name.split(/(\s+)/).map((w, k) => (/\s/.test(w) ? w : word(w, k === 0))).join('');
}
