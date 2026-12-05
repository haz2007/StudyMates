import { Copy, Plus, Trash2, X } from "lucide-react";
import type { ReactNode } from "react";

import type { PlaceOut } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import {
  addWindow,
  CLASS_FILTER_HINT,
  CLASS_FILTERS,
  closeDay,
  copyDay,
  type DayWindow,
  MAX_DAY_WINDOWS,
  openDay,
  RULE_HINTS,
  RULE_LABELS,
  type RuleDraft,
} from "@/lib/rules";
import { WEEKDAYS } from "@/lib/schedule";
import { cn } from "@/lib/utils";

const SHORT_DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

type Change = (rule: RuleDraft) => void;

function toNumber(value: string): number {
  return value === "" ? Number.NaN : Number(value);
}

function Row({
  children,
  onRemove,
  label,
  disabled,
}: {
  children: ReactNode;
  onRemove: () => void;
  label: string;
  disabled: boolean;
}) {
  return (
    <div className="flex flex-wrap items-end gap-2">
      {children}
      {disabled ? null : (
        <Button
          variant="ghost"
          size="icon"
          className="mb-1"
          aria-label={label}
          onClick={onRemove}
        >
          <Trash2 aria-hidden="true" />
        </Button>
      )}
    </div>
  );
}

function WeekdayPicker({
  value,
  onChange,
  legend,
}: {
  value: number[];
  onChange: (days: number[]) => void;
  legend: string;
}) {
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className="mb-1.5 text-sm font-bold">{legend}</legend>
      <div className="flex flex-wrap gap-3">
        {SHORT_DAYS.map((day, weekday) => (
          <Checkbox
            key={day}
            label={<span title={WEEKDAYS[weekday]}>{day}</span>}
            checked={value.includes(weekday)}
            onChange={(event) =>
              onChange(
                event.target.checked
                  ? [...value, weekday].sort((a, b) => a - b)
                  : value.filter((item) => item !== weekday),
              )
            }
          />
        ))}
      </div>
    </fieldset>
  );
}

function MinutesField({
  label,
  value,
  onChange,
  hint,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  hint?: string;
}) {
  return (
    <Field label={label} hint={hint}>
      <Input
        type="number"
        inputMode="numeric"
        min={0}
        className="w-28"
        value={Number.isNaN(value) ? "" : value}
        onChange={(event) => onChange(toNumber(event.target.value))}
      />
    </Field>
  );
}

type WorkingHoursDraft = Extract<RuleDraft, { kind: "working_hours" }>;

/** The week, a row a day: a day is ticked when lessons are possible, with its hours. */
function WorkingHoursFields({
  rule,
  disabled,
  onChange,
}: {
  rule: WorkingHoursDraft;
  disabled: boolean;
  onChange: Change;
}) {
  const set = (windows: DayWindow[]) => onChange({ ...rule, windows });
  const workingDays = new Set(rule.windows.map((window) => window.weekday));
  return (
    <div className="flex flex-col divide-y divide-ink/5">
      {WEEKDAYS.map((day, weekday) => {
        const windows = rule.windows
          .map((window, index) => ({ window, index }))
          .filter(({ window }) => window.weekday === weekday);
        const setWindow = (index: number, changes: Partial<DayWindow>) =>
          set(
            rule.windows.map((item, i) =>
              i === index ? { ...item, ...changes } : item,
            ),
          );
        return (
          <div
            key={day}
            className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2"
          >
            <Checkbox
              className="w-36 font-semibold"
              label={day}
              checked={windows.length > 0}
              onChange={(event) =>
                set(
                  event.target.checked
                    ? openDay(rule.windows, weekday)
                    : closeDay(rule.windows, weekday),
                )
              }
            />
            {windows.length === 0 ? (
              <span className="text-sm text-ink-muted">Нет занятий</span>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                {windows.map(({ window, index }, n) => {
                  const which = n === 0 ? "" : ` (окно ${n + 1})`;
                  return (
                    <div key={index} className="flex items-center gap-1">
                      <Input
                        type="time"
                        aria-label={`${day}: с${which}`}
                        className="h-9 w-28"
                        value={window.start}
                        onChange={(event) =>
                          setWindow(index, { start: event.target.value })
                        }
                      />
                      <span aria-hidden="true">–</span>
                      <Input
                        type="time"
                        aria-label={`${day}: до${which}`}
                        className="h-9 w-28"
                        value={window.end}
                        onChange={(event) =>
                          setWindow(index, { end: event.target.value })
                        }
                      />
                      {disabled || n === 0 ? null : (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`${day}: убрать окно ${n + 1}`}
                          title="Убрать окно"
                          onClick={() =>
                            set(rule.windows.filter((_, i) => i !== index))
                          }
                        >
                          <X aria-hidden="true" />
                        </Button>
                      )}
                    </div>
                  );
                })}
                {disabled || windows.length >= MAX_DAY_WINDOWS ? null : (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`${day}: ещё окно`}
                    title="Ещё окно в этот день, например после перерыва"
                    onClick={() => set(addWindow(rule.windows, weekday))}
                  >
                    <Plus aria-hidden="true" />
                  </Button>
                )}
                {disabled || workingDays.size < 2 ? null : (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`${day}: такие же часы в остальные дни`}
                    title="Такие же часы во все отмеченные дни"
                    onClick={() => set(copyDay(rule.windows, weekday))}
                  >
                    <Copy aria-hidden="true" />
                  </Button>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function RuleFields({
  rule,
  places,
  disabled,
  onChange,
}: {
  rule: RuleDraft;
  places: PlaceOut[];
  disabled: boolean;
  onChange: Change;
}) {
  switch (rule.kind) {
    case "working_hours":
      return (
        <WorkingHoursFields
          rule={rule}
          disabled={disabled}
          onChange={onChange}
        />
      );
    case "days_off": {
      const dates = rule.dates ?? [];
      return (
        <div className="flex flex-col gap-3">
          <WeekdayPicker
            legend="Каждую неделю"
            value={rule.weekdays ?? []}
            onChange={(weekdays) => onChange({ ...rule, weekdays })}
          />
          {dates.map((span, index) => {
            const setSpan = (changes: Partial<typeof span>) =>
              onChange({
                ...rule,
                dates: dates.map((item, i) =>
                  i === index ? { ...item, ...changes } : item,
                ),
              });
            return (
              <Row
                key={index}
                disabled={disabled}
                label={`Удалить период ${index + 1}`}
                onRemove={() =>
                  onChange({
                    ...rule,
                    dates: dates.filter((_, i) => i !== index),
                  })
                }
              >
                <Field label="С">
                  <Input
                    type="date"
                    value={span.start}
                    onChange={(event) => setSpan({ start: event.target.value })}
                  />
                </Field>
                <Field label="По">
                  <Input
                    type="date"
                    value={span.end}
                    onChange={(event) => setSpan({ end: event.target.value })}
                  />
                </Field>
                <Field label="Название">
                  <Input
                    value={span.title ?? ""}
                    placeholder="Отпуск"
                    onChange={(event) => setSpan({ title: event.target.value })}
                  />
                </Field>
              </Row>
            );
          })}
          {disabled ? null : (
            <Button
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() =>
                onChange({
                  ...rule,
                  dates: [...dates, { start: "", end: "", title: "" }],
                })
              }
            >
              <Plus aria-hidden="true" />
              Добавить даты
            </Button>
          )}
        </div>
      );
    }
    case "buffer":
    case "travel": {
      const overrides = rule.places ?? [];
      const unused = places.filter(
        (place) => !overrides.some((item) => item.place_id === place.id),
      );
      return (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-start gap-3">
            <MinutesField
              label="Минут"
              hint={
                places.length > 0
                  ? "Для мест ниже можно указать своё время."
                  : undefined
              }
              value={rule.minutes}
              onChange={(minutes) => onChange({ ...rule, minutes })}
            />
            <div className="max-w-xs">
              <Field label="Для каких пар" hint={CLASS_FILTER_HINT}>
                <Select
                  className="w-48"
                  value={rule.classes}
                  onChange={(event) =>
                    onChange({
                      ...rule,
                      classes: event.target.value as typeof rule.classes,
                    })
                  }
                >
                  {CLASS_FILTERS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          </div>
          {overrides.map((item, index) => (
            <Row
              key={item.place_id}
              disabled={disabled}
              label={`Удалить время для места ${index + 1}`}
              onRemove={() =>
                onChange({
                  ...rule,
                  places: overrides.filter((_, i) => i !== index),
                })
              }
            >
              <Field label="Место">
                <Select
                  className="w-48"
                  value={item.place_id}
                  onChange={(event) =>
                    onChange({
                      ...rule,
                      places: overrides.map((other, i) =>
                        i === index
                          ? { ...other, place_id: event.target.value }
                          : other,
                      ),
                    })
                  }
                >
                  {places
                    .filter(
                      (place) =>
                        place.id === item.place_id ||
                        unused.some((free) => free.id === place.id),
                    )
                    .map((place) => (
                      <option key={place.id} value={place.id}>
                        {place.name}
                      </option>
                    ))}
                </Select>
              </Field>
              <MinutesField
                label="Минут"
                value={item.minutes}
                onChange={(minutes) =>
                  onChange({
                    ...rule,
                    places: overrides.map((other, i) =>
                      i === index ? { ...other, minutes } : other,
                    ),
                  })
                }
              />
            </Row>
          ))}
          {disabled || unused.length === 0 ? null : (
            <Button
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() =>
                onChange({
                  ...rule,
                  places: [
                    ...overrides,
                    { place_id: unused[0]!.id, minutes: rule.minutes },
                  ],
                })
              }
            >
              <Plus aria-hidden="true" />
              Своё время для места
            </Button>
          )}
        </div>
      );
    }
    case "online_only":
      return (
        <WeekdayPicker
          legend="Дни"
          value={rule.weekdays}
          onChange={(weekdays) => onChange({ ...rule, weekdays })}
        />
      );
    case "daily_limit":
      return (
        <Field label="Занятий в день, не больше">
          <Input
            type="number"
            inputMode="numeric"
            min={1}
            max={20}
            className="w-28"
            value={Number.isNaN(rule.max_lessons) ? "" : rule.max_lessons}
            onChange={(event) =>
              onChange({ ...rule, max_lessons: toNumber(event.target.value) })
            }
          />
        </Field>
      );
    case "min_break":
      return (
        <MinutesField
          label="Минут"
          value={rule.minutes}
          onChange={(minutes) => onChange({ ...rule, minutes })}
        />
      );
  }
}

export function RuleCard({
  rule,
  index,
  places,
  disabled,
  error,
  highlighted,
  onChange,
  onRemove,
}: {
  rule: RuleDraft;
  index: number;
  places: PlaceOut[];
  disabled: boolean;
  error: string | undefined;
  highlighted: boolean;
  onChange: Change;
  onRemove: () => void;
}) {
  const title = `${index + 1}. ${RULE_LABELS[rule.kind]}`;
  return (
    <li
      aria-label={title}
      className={cn(
        "flex flex-col gap-3 rounded-xl border p-4 transition-colors",
        highlighted ? "border-accent-500 bg-accent-500/5" : "border-ink/10",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-bold">{title}</h3>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <Select
            aria-label={`Сила правила ${index + 1}`}
            className="h-9 w-auto"
            disabled={disabled}
            value={rule.hard ? "hard" : "soft"}
            onChange={(event) =>
              onChange({ ...rule, hard: event.target.value === "hard" })
            }
          >
            <option value="hard">Обязательно</option>
            <option value="soft">Желательно</option>
          </Select>
          {rule.hard ? null : (
            <Select
              aria-label={`Вес правила ${index + 1}`}
              title="Насколько важно: штраф слоту, который нарушает правило"
              className="h-9 w-auto"
              disabled={disabled}
              value={rule.weight}
              onChange={(event) =>
                onChange({ ...rule, weight: Number(event.target.value) })
              }
            >
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((weight) => (
                <option key={weight} value={weight}>
                  вес {weight}
                </option>
              ))}
            </Select>
          )}
          {disabled ? null : (
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Удалить правило ${index + 1}`}
              onClick={onRemove}
            >
              <Trash2 aria-hidden="true" />
            </Button>
          )}
        </div>
      </div>
      <p className="text-sm text-ink-muted">{RULE_HINTS[rule.kind]}</p>
      <fieldset disabled={disabled} className="min-w-0">
        <RuleFields
          rule={rule}
          places={places}
          disabled={disabled}
          onChange={onChange}
        />
      </fieldset>
      {error ? (
        <p className="text-xs font-semibold text-red-700">{error}</p>
      ) : null}
    </li>
  );
}
