import type { AvailabilityOut, ReasonOut } from "@/api/types";

export type Shade = "past" | "closed" | "soft" | "free";

/** A stretch of the week with one shade and every reason for it: nothing piles up. */
export type ShadeSegment = {
  start: string;
  end: string;
  shade: Shade;
  reasons: ReasonOut[];
};

type Layer = Shade | "busy";

// What a stretch shows when several zones cover it, the most important first: a class
// or a lesson owns its time outright, then time that has passed, then a rule that closes
// time, one that only spoils it, and free time last.
const ORDER: Layer[] = ["busy", "past", "closed", "soft", "free"];

function layerOf(reason: ReasonOut): Layer {
  if (reason.kind === "busy" || reason.kind === "lesson") return "busy";
  if (reason.kind === "past") return "past";
  return reason.hard ? "closed" : "soft";
}

/**
 * The background of the free-time calendar: free time and rule zones cut into stretches
 * that neither overlap nor touch one of the same shade, each with the most important
 * shade over it and the reasons for it. Time under a class or a lesson has no shade at
 * all: the block itself is drawn there, and nothing shows through or around it.
 */
export function shadeWeek(result: AvailabilityOut): ShadeSegment[] {
  const spans = [
    ...result.free.map((interval) => ({
      start: Date.parse(interval.start),
      end: Date.parse(interval.end),
      layer: "free" as Layer,
      reason: null,
    })),
    ...result.zones.map((zone) => ({
      start: Date.parse(zone.start),
      end: Date.parse(zone.end),
      layer: layerOf(zone.reason),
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
      over.some((span) => span.layer === candidate),
    )!;
    if (shade === "busy") continue;
    const reasons = unique(
      over
        .filter((span) => span.layer === shade && span.reason !== null)
        .map((span) => span.reason!),
    );
    // Neighbours with the same shade become one stretch: one wash, no seams in it.
    const last = segments.at(-1);
    if (last && last.to === from && last.shade === shade) {
      last.to = to;
      last.reasons = unique([...last.reasons, ...reasons]);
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
