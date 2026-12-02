/**
 * Money is stored in kopecks (integers) everywhere, as on the backend.
 * Rubles exist only at the edges: in inputs and on screen.
 */

const KOPECKS_IN_RUBLE = 100;
const MAX_KOPECKS = 10_000_000;

const rubleFormat = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

/** 150000 → "1 500 ₽", 150050 → "1 500,5 ₽". */
export function formatRubles(kopecks: number): string {
  return rubleFormat.format(kopecks / KOPECKS_IN_RUBLE);
}

/** Kopecks → the value for a rubles input: 150050 → "1500.50", 150000 → "1500". */
export function kopecksToInput(kopecks: number): string {
  const rubles = Math.trunc(kopecks / KOPECKS_IN_RUBLE);
  const rest = kopecks % KOPECKS_IN_RUBLE;
  return rest === 0
    ? String(rubles)
    : `${rubles}.${String(rest).padStart(2, "0")}`;
}

/**
 * What a person typed in rubles → kopecks, or null if it is not a valid price.
 * Accepts "1500", "1 500", "1500,5", "1500.50"; rejects negatives, more than two
 * decimals and amounts above the backend limit. No floats: "0.29" is exactly 29.
 */
export function parseRubles(input: string): number | null {
  const normalized = input.replace(/[\s ₽]/g, "").replace(",", ".");
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(normalized);
  if (!match) return null;
  const [, rubles = "0", fraction = ""] = match;
  const kopecks =
    Number(rubles) * KOPECKS_IN_RUBLE + Number(fraction.padEnd(2, "0"));
  return kopecks <= MAX_KOPECKS ? kopecks : null;
}
