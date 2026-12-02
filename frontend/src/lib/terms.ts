import type { LessonFormat, StudentTerms } from "@/api/types";
import { kopecksToInput, parseRubles } from "@/lib/money";

export type TermsDraft = {
  subject: string;
  price: string;
  duration: string;
  format: LessonFormat;
};

export type TermsErrors = Partial<Record<keyof TermsDraft, string>>;

export const EMPTY_TERMS: TermsDraft = {
  subject: "",
  price: "",
  duration: "60",
  format: "online",
};

export function termsToDraft(terms: StudentTerms): TermsDraft {
  return {
    subject: terms.subject,
    price: kopecksToInput(terms.price_kopecks),
    duration: String(terms.duration_minutes),
    format: terms.format,
  };
}

/** A draft → terms for the API, or the errors to show next to the fields. */
export function parseTerms(
  draft: TermsDraft,
):
  | { terms: StudentTerms; errors?: never }
  | { terms?: never; errors: TermsErrors } {
  const errors: TermsErrors = {};
  const subject = draft.subject.trim();
  const price = parseRubles(draft.price);
  const duration = Number(draft.duration);
  if (!subject) errors.subject = "Укажите предмет.";
  if (price === null) errors.price = "Введите сумму в рублях, например 1500.";
  if (!Number.isInteger(duration) || duration < 15 || duration > 600) {
    errors.duration = "От 15 до 600 минут.";
  }
  if (price === null || Object.keys(errors).length > 0) return { errors };
  return {
    terms: {
      subject,
      price_kopecks: price,
      duration_minutes: duration,
      format: draft.format,
    },
  };
}
