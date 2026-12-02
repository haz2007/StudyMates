import type { Action, GuardianPermissions } from "@/api/types";

export const PERMISSION_LABELS: Record<keyof GuardianPermissions, string> = {
  schedule: "Расписание",
  homework: "Домашние задания",
  finance: "Оплата",
  feedback: "Отзывы и оценки",
};

export const PERMISSION_KEYS = Object.keys(
  PERMISSION_LABELS,
) as (keyof GuardianPermissions)[];

export function permissionsSummary(value: GuardianPermissions): string {
  const granted = PERMISSION_KEYS.filter((key) => value[key] ?? true);
  if (granted.length === PERMISSION_KEYS.length) return "Полный доступ";
  if (granted.length === 0) return "Только профиль, без учебных данных";
  return granted.map((key) => PERMISSION_LABELS[key].toLowerCase()).join(", ");
}

/** The backend says what the current user may do with a student: just look it up. */
export function allows(actions: readonly Action[], action: Action): boolean {
  return actions.includes(action);
}
