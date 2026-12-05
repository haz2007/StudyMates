/**
 * Calendar colours. A class keeps its colour from week to week, an online class is drawn
 * hollow with a dashed edge, and the free-time picture tells closed time from past time.
 */

/** Dark enough for white text (4.5:1 and more), far enough apart to tell neighbours. */
export const SUBJECT_COLORS = [
  "#0e7c6b", // teal
  "#2f64c8", // blue
  "#8a46b8", // violet
  "#c0396b", // raspberry
  "#b4541a", // rust
  "#5f7a14", // olive
  "#0f7490", // ocean
  "#5a50c2", // indigo
  "#7d5a3c", // brown
  "#8c6a00", // ochre
  "#3d7a3a", // green
  "#b03a2e", // brick
];

/** Busy time without a name, and a student's classes next to yours. */
export const NEUTRAL = "#5b6478";

export const FREE = "#0e7c6b";
export const CLOSED = "#7b8784";
export const PAST = "#b9c2bf";
export const SOFT = "#ff7a59";
export const WRONG = "#b42318";

function subjectKey(title: string | null | undefined): string {
  return (title ?? "").trim().toLowerCase();
}

function slotOf(key: string): number {
  // FNV-1a: a cheap, stable spread of short strings.
  let hash = 0x811c9dc5;
  for (let i = 0; i < key.length; i += 1) {
    hash ^= key.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0) % SUBJECT_COLORS.length;
}

/**
 * Colours for a calendar's subjects. A subject takes the colour its name points to, or
 * the next free one when that is taken, so up to twelve subjects never share a colour,
 * and a new subject moves at most the few that collide with it. A title outside the list
 * still gets a steady colour; a block without a title is neutral.
 */
export function subjectColors(
  subjects: readonly string[],
): (title: string | null | undefined) => string {
  const keys = [...new Set(subjects.map(subjectKey))].filter(Boolean).sort();
  const taken = new Set<number>();
  const colors = new Map<string, string>();
  for (const key of keys) {
    let slot = slotOf(key);
    if (taken.size < SUBJECT_COLORS.length) {
      while (taken.has(slot)) slot = (slot + 1) % SUBJECT_COLORS.length;
    }
    taken.add(slot);
    colors.set(key, SUBJECT_COLORS[slot]!);
  }
  return (title) => {
    const key = subjectKey(title);
    if (!key) return NEUTRAL;
    return colors.get(key) ?? SUBJECT_COLORS[slotOf(key)]!;
  };
}

/** A pale wash of a colour for the inside of a hollow block. */
export function tint(color: string): string {
  return `${color}1f`;
}

/** FullCalendar colours of a class: filled in person, hollow online. */
export function classColors(color: string, online: boolean) {
  return online
    ? {
        backgroundColor: tint(color),
        borderColor: color,
        textColor: color,
        classNames: ["sm-online"],
      }
    : { backgroundColor: color, borderColor: color, textColor: "#ffffff" };
}
