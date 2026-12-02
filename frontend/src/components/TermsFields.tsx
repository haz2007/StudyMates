import { useId } from "react";

import type { LessonFormat } from "@/api/types";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { LESSON_FORMAT_LABELS } from "@/lib/format";
import type { TermsDraft, TermsErrors } from "@/lib/terms";

type Props = {
  value: TermsDraft;
  onChange: (value: TermsDraft) => void;
  errors?: TermsErrors;
  subjects?: readonly string[];
};

const DURATIONS = [30, 45, 60, 90, 120];

export function TermsFields({
  value,
  onChange,
  errors = {},
  subjects = [],
}: Props) {
  const listId = useId();
  const set = (patch: Partial<TermsDraft>) => onChange({ ...value, ...patch });
  const durations = DURATIONS.includes(Number(value.duration))
    ? DURATIONS
    : [...DURATIONS, Number(value.duration)].sort((a, b) => a - b);

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <Field label="Предмет" error={errors.subject}>
        <Input
          list={listId}
          maxLength={100}
          value={value.subject}
          onChange={(event) => set({ subject: event.target.value })}
        />
      </Field>
      <datalist id={listId}>
        {subjects.map((subject) => (
          <option key={subject} value={subject} />
        ))}
      </datalist>
      <Field label="Цена занятия, ₽" error={errors.price}>
        <Input
          inputMode="decimal"
          placeholder="1500"
          value={value.price}
          onChange={(event) => set({ price: event.target.value })}
        />
      </Field>
      <Field label="Длительность" error={errors.duration}>
        <Select
          value={value.duration}
          onChange={(event) => set({ duration: event.target.value })}
        >
          {durations.map((minutes) => (
            <option key={minutes} value={minutes}>
              {minutes} мин
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Формат">
        <Select
          value={value.format}
          onChange={(event) =>
            set({ format: event.target.value as LessonFormat })
          }
        >
          {Object.entries(LESSON_FORMAT_LABELS).map(([format, label]) => (
            <option key={format} value={format}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
    </div>
  );
}
