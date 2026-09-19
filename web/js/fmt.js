// THE ONLY NUMBER FORMATTER IN THE APPLICATION.
//
// One module means interval-only rendering is enforceable rather than
// aspirational: a grep for `toFixed` or `toLocaleString` outside this file is a
// complete audit, and `npm run audit` is just that grep.
//
// The rule this file exists to hold: A RANGE IS RENDERED AS A RANGE.
// The virgin polyester footprint is 2.2-6.5 kg CO2e/kg. A midpoint of 4.35 is
// a number no source supports, and once it exists it reaches a slide.

export const DASH = '–';   // en dash, the interval separator
export const EMPTY = '—';  // em dash, "there is no value here"

// --------------------------------------------------------------------------
// The structural constraint, mirroring Interval.__getattr__ in types.py.
// --------------------------------------------------------------------------

const FORBIDDEN = new Set([
  'midpoint', 'mid', 'centre', 'center', 'average', 'mean', 'typical',
  'collapse', 'single',
]);

/** Wraps the module so `fmt.midpoint(...)` throws an explanation, not
 *  `undefined is not a function`. The Python side does the same thing in
 *  `Interval.__getattr__`; this is that constraint on the other side of the
 *  wire. */
function guard(api) {
  return new Proxy(Object.freeze(api), {
    get(target, key) {
      if (typeof key === 'string' && FORBIDDEN.has(key.toLowerCase())) {
        throw new Error(
          `fmt has no ${key}(), deliberately. Collapsing a published range to ` +
          `a single number invents precision that no source supports. Render ` +
          `the interval with fmt.interval(). If you genuinely need the Monte ` +
          `Carlo median that is p50, and it is NOT the midpoint of a range. ` +
          `See docs/product/honesty-charter.md.`
        );
      }
      return target[key];
    },
  });
}

// --------------------------------------------------------------------------
// Primitives
// --------------------------------------------------------------------------

const has = (x) => x !== null && x !== undefined && Number.isFinite(x);

/** A plain number with thousands separators. Never rounds to something tidy. */
export function num(x, dp = 2) {
  if (!has(x)) return EMPTY;
  return x.toLocaleString('en-GB', {
    minimumFractionDigits: dp,
    maximumFractionDigits: dp,
  });
}

/** Integers: counts of candidates, positions, entries. */
export function count(x) {
  if (!has(x)) return EMPTY;
  return Math.round(x).toLocaleString('en-GB');
}

/** Picks a sensible precision from the magnitude, so 0.0015 survives. */
export function auto(x) {
  if (!has(x)) return EMPTY;
  const a = Math.abs(x);
  if (a === 0) return '0';
  if (a >= 1000) return count(x);
  if (a >= 10) return num(x, 1);
  if (a >= 1) return num(x, 2);
  if (a >= 0.01) return num(x, 3);
  return x.toPrecision(2);
}

// --------------------------------------------------------------------------
// Intervals - the reason this module exists
// --------------------------------------------------------------------------

const UNIT_DISPLAY = {
  'kg CO2e per tonne': 'kg CO₂e/t',
  't CO2e per year': 't CO₂e/yr',
  'kg CO2e per kg': 'kg CO₂e/kg',
  'fraction': '',
  'fraction of avoided emissions': 'of avoided emissions',
  'fraction per C above ambient': 'per °C above ambient',
};

export function unit(u) {
  if (!u) return '';
  return Object.prototype.hasOwnProperty.call(UNIT_DISPLAY, u) ? UNIT_DISPLAY[u] : u;
}

/**
 * `low - high unit`. ALWAYS. There is no single-number form of an interval and
 * no option to request one.
 */
export function interval(iv, { withUnit = true, dp = null } = {}) {
  if (!iv || !has(iv.low) || !has(iv.high)) return EMPTY;
  // ONE precision for both ends. Formatting each independently gives
  // `374.0 - 2,795`, where the two halves of a single range disagree about how
  // precise the model is.
  const f = dp === null ? pairFormatter(iv.low, iv.high) : (v) => num(v, dp);
  const body = `${f(iv.low)} ${DASH} ${f(iv.high)}`;
  const u = withUnit ? unit(iv.unit) : '';
  return u ? `${body} ${u}` : body;
}

/** Chooses decimal places from the LARGER end, then applies them to both. */
function pairFormatter(lo, hi) {
  const a = Math.max(Math.abs(lo), Math.abs(hi));
  if (a >= 1000) return (v) => count(v);
  if (a >= 10) return (v) => num(v, 1);
  if (a >= 1) return (v) => num(v, 2);
  if (a >= 0.01) return (v) => num(v, 3);
  return (v) => num(v, 4);
}

/**
 * The Monte Carlo 5th-95th percentile band, labelled as what it is.
 * A Monte Carlo genuinely produces a median; it is not the midpoint of a range.
 */
export function band(iv) {
  if (!iv || !has(iv.p05) || !has(iv.p95)) return EMPTY;
  const f = pairFormatter(iv.p05, iv.p95);
  return `${f(iv.p05)} ${DASH} ${f(iv.p95)}`;
}

// --------------------------------------------------------------------------
// Domain-specific
// --------------------------------------------------------------------------

export function pct(x, dp = 1) {
  if (!has(x)) return EMPTY;
  return `${num(x, dp)}%`;
}

/** Takes a fraction (0.625) and renders a percentage (62.5%). */
export function ratePct(x, dp = 1) {
  if (!has(x)) return EMPTY;
  return pct(x * 100, dp);
}

export function ms(x, dp = 1) {
  if (!has(x)) return EMPTY;
  if (x >= 1000) return `${num(x / 1000, 2)} s`;
  return `${num(x, dp)} ms`;
}

export function secs(x, dp = 2) {
  if (!has(x)) return EMPTY;
  return `${num(x, dp)} s`;
}

export function gib(x, dp = 2) {
  if (!has(x)) return EMPTY;
  return `${num(x, dp)} GiB`;
}

export function bytes(x) {
  if (!has(x)) return EMPTY;
  if (x >= 1024 * 1024) return `${num(x / 1048576, 2)} MiB`;
  if (x >= 1024) return `${num(x / 1024, 1)} KiB`;
  return `${count(x)} B`;
}

export function angstrom(x, dp = 2) {
  if (!has(x)) return EMPTY;
  return `${num(x, dp)} Å`;
}

/** A score on an arbitrary axis. NEVER given a physical unit. */
export function score(x, dp = 3) {
  if (!has(x)) return EMPTY;
  const s = num(x, dp);
  return x > 0 ? `+${s}` : s;
}

/**
 * p-values from a permutation test are bounded below by 1/(draws+1). Printing
 * `p = 0` would claim a precision the method cannot deliver.
 */
export function pval(p, draws = 10000) {
  if (!has(p)) return EMPTY;
  const floor = 1 / (draws + 1);
  if (p <= floor * 1.0001) return `≤ ${floor.toExponential(0)}`;
  if (p < 0.001) return p.toExponential(1);
  return num(p, 4);
}

/** Scientific notation, for a delta that is meant to be read as "tiny". */
export function sci(x, dp = 2) {
  if (!has(x)) return EMPTY;
  return x.toExponential(dp);
}

/**
 * The feedstock fit, which spans four orders of magnitude across the sliders.
 *
 * A flat four decimal places was fine at 50 °C, where fit runs 0.08-0.40. At
 * 70 °C the column read `0.0000` for most of the shortlist, and two variants
 * a hundredfold apart printed the same thing - so the one column that is
 * supposed to respond to the feedstock looked dead exactly when a judge was
 * moving the sliders. Below the point where four decimals stop separating
 * anything, this drops to scientific notation rather than to zeros.
 */
export function fit(x) {
  if (!has(x)) return EMPTY;
  if (x === 0) return num(0, 4);
  return Math.abs(x) >= 1e-3 ? num(x, 4) : sci(x, 2);
}

/** A multiplicative factor: `2.955x`. Never rendered as a percentage. */
export function ratio(x, dp = 3) {
  if (!has(x)) return EMPTY;
  return `${num(x, dp)}×`;
}

export function sha(hex, head = 12) {
  if (!hex) return EMPTY;
  return hex.slice(0, head);
}

export function isoDate(s) {
  if (!s) return EMPTY;
  return String(s).slice(0, 10);
}

export function isoTime(s) {
  if (!s) return EMPTY;
  return String(s).slice(0, 19).replace('T', ' ');
}

/** `Q127L + S169A + R59S`, or the single substitution. */
export function mutations(list) {
  if (!list || !list.length) return 'wild type';
  return list.join(' + ');
}

export default guard({
  DASH, EMPTY, num, count, auto, unit, interval, band, pct, ratePct, ms, secs,
  gib, bytes, angstrom, score, pval, sci, fit, ratio, sha, isoDate, isoTime,
  mutations,
});
