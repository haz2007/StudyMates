import { BookOpen, GraduationCap, Users } from "lucide-react";
import type { ComponentType, SVGProps } from "react";

import type { Role } from "@/api/types";
import { cn } from "@/lib/utils";

const OPTIONS: {
  role: Role;
  title: string;
  text: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
}[] = [
  {
    role: "tutor",
    title: "Репетитор",
    text: "Веду учеников и расписание",
    Icon: GraduationCap,
  },
  {
    role: "student",
    title: "Ученик",
    text: "Занимаюсь с репетитором",
    Icon: BookOpen,
  },
  {
    role: "parent",
    title: "Родитель",
    text: "Слежу за занятиями ребёнка",
    Icon: Users,
  },
];

type Props = {
  value: Role;
  onChange: (role: Role) => void;
  /** Roles that cannot be picked, e.g. the ones a user already has. */
  exclude?: readonly Role[];
  legend?: string;
};

export function RolePicker({
  value,
  onChange,
  exclude = [],
  legend = "Кто вы?",
}: Props) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1.5 text-sm font-bold">{legend}</legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {OPTIONS.filter((option) => !exclude.includes(option.role)).map(
          ({ role, title, text, Icon }) => (
            <label
              key={role}
              className={cn(
                "flex cursor-pointer flex-col gap-1 rounded-xl border p-3 transition-colors has-focus-visible:ring-3 has-focus-visible:ring-brand-300",
                value === role
                  ? "border-brand-500 bg-brand-50"
                  : "border-ink/15 bg-white hover:border-brand-300",
              )}
            >
              <input
                type="radio"
                name="role"
                value={role}
                checked={value === role}
                onChange={() => onChange(role)}
                className="sr-only"
              />
              <Icon aria-hidden="true" className="size-5 text-brand-500" />
              <span className="font-bold">{title}</span>
              <span className="text-xs text-ink-muted">{text}</span>
            </label>
          ),
        )}
      </div>
    </fieldset>
  );
}
