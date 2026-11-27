const PRE_PRIMARY = {
  play: -4, playgroup: -4, "play group": -4, pg: -4, nursery: -3, nur: -3,
  kg: -2, kg1: -2, "kg-1": -2, "kg 1": -2, kg2: -1, "kg-2": -1, "kg 2": -1,
};
const ROMAN = { i: 1, ii: 2, iii: 3, iv: 4, v: 5, vi: 6, vii: 7, viii: 8, ix: 9, x: 10, xi: 11, xii: 12 };

/** Play < Nursery < KG < I/1 < II/2 ... < X/10; anything else last, A–Z. */
export function standardRank(standard) {
  const s = String(standard || "").toLowerCase().replace("class", "").replace("std", "").trim().replace(/\s+/g, " ");
  if (s in PRE_PRIMARY) return [PRE_PRIMARY[s], ""];
  if (s in ROMAN) return [ROMAN[s], ""];
  if (/^\d+$/.test(s)) return [Number(s), ""];
  return [100, s];
}

function compareRank(a, b) {
  return a[0] - b[0] || a[1].localeCompare(b[1]);
}

export function sortClasses(classes) {
  return [...classes].sort(
    (a, b) => compareRank(standardRank(a.standard), standardRank(b.standard)) || a.section.localeCompare(b.section),
  );
}

/** Sort key for "VI-A" style labels. */
export function compareClassNames(a, b) {
  const split = (n) => {
    const i = String(n || "").lastIndexOf("-");
    return i < 0 ? [n, ""] : [n.slice(0, i), n.slice(i + 1)];
  };
  const [sa, xa] = split(a);
  const [sb, xb] = split(b);
  return compareRank(standardRank(sa), standardRank(sb)) || xa.localeCompare(xb);
}

export const classLabel = (c) => (c ? `${c.standard}-${c.section}` : "—");

/** "08:00:00" -> "08:00" */
export const hhmm = (t) => (t ? String(t).slice(0, 5) : "");

export const DAY_SHORT = { 1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat" };

/** Earliest start / latest end over all periods (incl. breaks) = the school day. */
export function schoolHours(periods) {
  if (!periods.length) return { start: "08:00", end: "14:00" };
  const starts = periods.map((p) => hhmm(p.start_time)).sort();
  const ends = periods.map((p) => hhmm(p.end_time)).sort();
  return { start: starts[0], end: ends[ends.length - 1] };
}
