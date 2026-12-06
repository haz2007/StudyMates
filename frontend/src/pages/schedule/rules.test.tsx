import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type {
  AvailabilityOut,
  AvailabilityRequest,
  CalendarOut,
  RuleIn,
  TutorStudentItem,
} from "@/api/types";
import { makeMe, mockApi, type Call } from "@/test/api";
import { renderApp } from "@/test/render";

const BUFFER: RuleIn = {
  id: "rule-1",
  kind: "buffer",
  hard: true,
  weight: 1,
  minutes: 30,
  places: [],
  classes: "any",
};

function calendar(overrides: Partial<CalendarOut> = {}): CalendarOut {
  return {
    user_id: "user-1",
    student_id: null,
    timezone: "Europe/Moscow",
    allowed_actions: ["calendar.view", "calendar.manage"],
    sources: [],
    places: [],
    rules: [BUFFER],
    subjects: ["Матанализ"],
    ...overrides,
  };
}

function at(hour: number): string {
  const day = new Date();
  day.setDate(day.getDate() + 1);
  day.setHours(hour, 0, 0, 0);
  return day.toISOString();
}

function availability(
  overrides: Partial<AvailabilityOut> = {},
): AvailabilityOut {
  return {
    timezone: "Europe/Moscow",
    duration_minutes: 60,
    format: "online",
    free: [{ start: at(11), end: at(14) }],
    slots: [
      { start: at(12), end: at(13), penalty: 2, reasons: [] },
      { start: at(11), end: at(12), penalty: 0, reasons: [] },
    ],
    zones: [
      {
        start: at(9),
        end: at(10),
        reason: {
          kind: "busy",
          side: "own",
          hard: true,
          weight: 0,
          rule_index: null,
          title: "Матанализ",
        },
      },
    ],
    truncated: false,
    explanation: null,
    ...overrides,
  };
}

const IVAN: TutorStudentItem = {
  id: "tutoring-1",
  subject: "Математика",
  price_kopecks: 150_000,
  duration_minutes: 90,
  format: "offline",
  created_at: "2026-12-01T10:00:00Z",
  student: { id: "student-1", full_name: "Иван Ученик", has_account: true },
};

function previews(calls: Call[]): AvailabilityRequest[] {
  return calls
    .filter((call) => call.path === "/api/schedule/availability")
    .map((call) => call.body as AvailabilityRequest);
}

describe("rules and free time", () => {
  // A Wednesday morning: "tomorrow" in the fixtures stays in the calendar's week,
  // whatever day the tests run on. Only Date is faked, timers stay real.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 9, 8));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("previews unsaved rules and saves them", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/tutor/students": { body: [] },
      "POST /api/schedule/availability": { body: availability() },
      "PUT /api/schedule/rules": (body) => ({
        body: (body as { rules: RuleIn[] }).rules.map((rule, index) => ({
          ...rule,
          id: rule.id ?? `new-${index}`,
        })),
      }),
    });
    const { user } = renderApp("/app/schedule/rules");

    // The week loads with the saved rules.
    expect(
      await screen.findByRole("button", { name: /11:00–12:00/ }),
    ).toBeInTheDocument();
    expect(previews(calls)[0]?.rules).toEqual([BUFFER]);

    // Rules have a tab of their own; the preview keeps up from either tab.
    await user.click(screen.getByRole("tab", { name: /Правила/ }));
    const rule = within(
      screen.getByRole("listitem", { name: "1. Буфер после занятости" }),
    );
    await user.clear(rule.getByLabelText("Минут"));
    await user.type(rule.getByLabelText("Минут"), "45");
    await user.selectOptions(rule.getByLabelText("Для каких пар"), "offline");

    // The preview asks again with the rule as it is now, before anything is saved.
    await waitFor(() =>
      expect(previews(calls).at(-1)?.rules).toEqual([
        { ...BUFFER, minutes: 45, classes: "offline" },
      ]),
    );
    expect(calls.some((call) => call.method === "PUT")).toBe(false);
    expect(
      screen.getByText("Есть несохранённые изменения"),
    ).toBeInTheDocument();

    await user.selectOptions(
      screen.getByLabelText("Добавить правило"),
      "min_break",
    );
    await user.click(screen.getByRole("button", { name: "Сохранить правила" }));

    expect(await screen.findByText("Сохранено")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      rules: [
        { ...BUFFER, minutes: 45, classes: "offline" },
        { id: null, kind: "min_break", hard: true, weight: 1, minutes: 15 },
      ],
    });
  });

  it("working hours cover the whole week, a row a day", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar({ rules: [] }) },
      "GET /api/tutor/students": { body: [] },
      "POST /api/schedule/availability": { body: availability() },
    });
    const { user } = renderApp("/app/schedule/rules?tab=rules");

    await user.selectOptions(
      await screen.findByLabelText("Добавить правило"),
      "working_hours",
    );
    const rule = within(
      screen.getByRole("listitem", { name: "1. Рабочие часы" }),
    );
    // Weekdays are ticked, the weekend is there to tick.
    expect(rule.getByRole("checkbox", { name: "Пятница" })).toBeChecked();
    expect(rule.getByRole("checkbox", { name: "Суббота" })).not.toBeChecked();
    expect(rule.getAllByText("Нет занятий")).toHaveLength(2);

    await user.click(rule.getByRole("checkbox", { name: "Суббота" }));
    await user.clear(rule.getByLabelText("Суббота: до"));
    await user.type(rule.getByLabelText("Суббота: до"), "14:00");
    await user.click(rule.getByRole("button", { name: "Суббота: ещё окно" }));
    await user.click(rule.getByRole("checkbox", { name: "Понедельник" }));

    await waitFor(() =>
      expect(previews(calls).at(-1)?.rules).toEqual([
        expect.objectContaining({
          kind: "working_hours",
          windows: [
            ...[1, 2, 3, 4].map((weekday) => ({
              weekday,
              start: "10:00",
              end: "20:00",
            })),
            { weekday: 5, start: "10:00", end: "14:00" },
            { weekday: 5, start: "15:00", end: "17:00" },
          ],
        }),
      ]),
    );
  });

  it("does not preview or save a broken rule", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/tutor/students": { body: [] },
      "POST /api/schedule/availability": { body: availability() },
    });
    const { user } = renderApp("/app/schedule/rules?tab=rules");

    const rule = within(
      await screen.findByRole("listitem", { name: "1. Буфер после занятости" }),
    );
    await user.clear(rule.getByLabelText("Минут"));
    await user.type(rule.getByLabelText("Минут"), "999");

    expect(await rule.findByText("От 0 до 300 минут.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Сохранить правила" }),
    ).toBeDisabled();
    // Typing has paused long enough for a preview, but the broken rule is never sent.
    await new Promise((resolve) => setTimeout(resolve, 500));
    const sent = previews(calls).map((body) => JSON.stringify(body.rules));
    expect(sent.some((rules) => rules.includes('"minutes":999'))).toBe(false);
  });

  it("explains a chosen time and lists the best slots first", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/tutor/students": { body: [] },
      "POST /api/schedule/availability": (body) => {
        const request = body as AvailabilityRequest;
        if (!request.explain_at) return { body: availability() };
        return {
          body: availability({
            explanation: {
              start: request.explain_at,
              end: at(13),
              available: true,
              penalty: 2,
              reasons: [
                {
                  kind: "working_hours",
                  side: "own",
                  hard: false,
                  weight: 2,
                  rule_index: 0,
                  title: null,
                },
              ],
            },
          }),
        };
      },
    });
    const { user } = renderApp("/app/schedule/rules");

    const best = await screen.findByRole("region", {
      name: /Лучшие варианты/,
    });
    const buttons = within(best).getAllByRole("button");
    // No penalty first, then the slot that breaks a wish.
    expect(buttons[0]).toHaveTextContent(/11:00–12:00/);
    expect(buttons[1]).toHaveTextContent(/12:00–13:00.*−2/);

    await user.click(buttons[1]!);

    expect(await screen.findByText(/можно, штраф 2/)).toBeInTheDocument();
    expect(
      screen.getByText("Вне рабочих часов (правило 1), −2"),
    ).toBeInTheDocument();
    expect(previews(calls).at(-1)?.explain_at).toBe(at(12));
  });

  it("a tutor sees the time that suits a student", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/tutor/students": { body: [IVAN] },
      "POST /api/schedule/availability": { body: availability() },
    });
    const { user } = renderApp("/app/schedule/rules");

    await screen.findByRole("option", { name: "Иван Ученик, Математика" });
    await user.selectOptions(screen.getByLabelText("С учеником"), "tutoring-1");

    // The tutoring's own terms: 90 minutes, offline.
    await waitFor(() =>
      expect(previews(calls).at(-1)).toMatchObject({
        tutoring_id: "tutoring-1",
        duration_minutes: 90,
        format: "offline",
      }),
    );
    expect(screen.getByLabelText("Длительность")).toHaveValue("90");
  });

  it("opens with a student chosen from the tutor's list", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/tutor/students": { body: [IVAN] },
      "POST /api/schedule/availability": { body: availability() },
    });
    renderApp("/app/schedule/rules?tutoring=tutoring-1");

    await waitFor(() =>
      expect(previews(calls).at(-1)?.tutoring_id).toBe("tutoring-1"),
    );
  });

  it("someone else's rules are read-only", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": {
        body: calendar({
          user_id: "user-2",
          allowed_actions: ["calendar.view"],
        }),
      },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Иван Ученик",
          birth_date: null,
          has_account: true,
          guardian_consent_required: true,
          tutorings: [],
          guardians: [],
          allowed_actions: ["student.view", "student.schedule"],
        },
      },
      "POST /api/schedule/availability": { body: availability() },
    });
    renderApp("/app/schedule/rules?student=student-1&tab=rules");

    expect(
      await screen.findByRole("heading", { name: "Правила: Иван Ученик" }),
    ).toBeInTheDocument();
    const rule = within(
      screen.getByRole("listitem", { name: "1. Буфер после занятости" }),
    );
    expect(rule.getByLabelText("Минут")).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: "Сохранить правила" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("С учеником")).not.toBeInTheDocument();
    // Saved rules are used: nothing unsaved is sent.
    await waitFor(() => expect(previews(calls).length).toBeGreaterThan(0));
    expect(previews(calls).every((body) => body.rules === null)).toBe(true);
  });
});
