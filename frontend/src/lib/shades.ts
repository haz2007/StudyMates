import type { AvailabilityOut, ReasonOut } from "@/api/types";

export type Shade = "past" | "closed" | "soft" | "free";

/** A stretch of the week with one shade: the zones under it never pile up. */
export type ShadeSegment = {
  start: string;
  end: string;
  shade: Shade;
  reasons: ReasonOut[];
};

// What a stretch shows when several zones cover it: time that has passed is gone
// whatever the rules say, a rule that closes time beats one that only spoils it.
const ORDER: Shade[] = ["past", "closed", "soft", "free"];

function shadeOf(reason: ReasonOut): Shade {
  if (reason.kind === "past") return "past";
  return reason.hard ? "closed" : "soft";
}

/**
 * The background of the free-time calendar: free time and rule zones cut into stretches
 * that do not overlap, each with the strongest shade over it and the reasons for it.
 * Busy blocks and lessons are not here: they are drawn as blocks of their own.
 */
export function shadeWeek(result: AvailabilityOut): ShadeSegment[] {
  const spans = [
    ...result.free.map((interval) => ({
      start: Date.parse(interval.start),
      end: Date.parse(interval.end),
      shade: "free" as Shade,
      reason: null,
    })),
    ...result.zones
      .filter(
        ({ reason }) => reason.kind !== "busy" && reason.kind !== "lesson",
      )
      .map((zone) => ({
        start: Date.parse(zone.start),
        end: Date.parse(zone.end),
        shade: shadeOf(zone.reason),
        reason: zone.reason,
      })),
  ];
  const cuts = [
    ...new Set(spans.flatMap((span) => [span.start, span.end])),
  ].sort((a, b) => a - b);

  const segments: {
    from: number;
    to: number;
    shade: Shade;
    reasons: ReasonOut[];
  }[] = [];
  for (let i = 0; i + 1 < cuts.length; i += 1) {
    const from = cuts[i]!;
    const to = cuts[i + 1]!;
    const over = spans.filter((span) => span.start < to && span.end > from);
    if (over.length === 0) continue;
    const shade = ORDER.find((candidate) =>
      over.some((span) => span.shade === candidate),
    )!;
    const reasons = unique(
      over
        .filter((span) => span.shade === shade && span.reason !== null)
        .map((span) => span.reason!),
    );
    const last = segments.at(-1);
    if (
      last &&
      last.to === from &&
      last.shade === shade &&
      JSON.stringify(last.reasons) === JSON.stringify(reasons)
    ) {
      last.to = to;
      continue;
    }
    segments.push({ from, to, shade, reasons });
  }
  return segments.map(({ from, to, shade, reasons }) => ({
    start: new Date(from).toISOString(),
    end: new Date(to).toISOString(),
    shade,
    reasons,
  }));
}

function unique(reasons: ReasonOut[]): ReasonOut[] {
  const seen = new Set<string>();
  return reasons.filter((reason) => {
    const key = JSON.stringify(reason);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
