import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CalendarOut, SourceOut, StudentDetail } from "@/api/types";
import { apiError, makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

function todayAt(hour: number): string {
  const day = new Date();
  day.setHours(hour, 0, 0, 0);
  return day.toISOString();
}

function source(overrides: Partial<SourceOut> = {}): SourceOut {
  return {
    id: "source-1",
    kind: "template",
    name: "Пары",
    timezone: "Europe/Moscow",
    default_place_id: null,
    term_start: "2026-09-01",
    term_end: "2026-12-30",
    parity_anchor: "2026-09-01",
    ics_url: null,
    last_synced_at: "2026-12-03T10:00:00Z",
    last_sync_error: null,
    last_sync_changes: {
      added: 12,
      updated: 0,
      removed: 0,
      skipped: 0,
      truncated: false,
    },
    entries: [
      {
        id: "entry-1",
        weekday: 0,
        starts_at: "09:00:00",
        ends_at: "10:30:00",
        weeks: "every",
        title: "Матанализ",
        place_id: null,
        online: false,
      },
    ],
    breaks: [],
    ...overrides,
  };
}

function calendar(overrides: Partial<CalendarOut> = {}): CalendarOut {
  return {
    user_id: "user-1",
    student_id: null,
    timezone: "Europe/Moscow",
    allowed_actions: ["calendar.view", "calendar.manage"],
    sources: [source()],
    places: [{ id: "place-1", name: "Главный корпус", address: null }],
    rules: [],
    subjects: ["Английский", "Матанализ"],
    ...overrides,
  };
}

const BUSY = [
  {
    id: "block-1",
    source_id: "source-1",
    starts_at: todayAt(12),
    ends_at: todayAt(13),
    title: "Матанализ",
    location: "ауд. 512",
    place_id: null,
    online: false,
  },
  {
    id: "block-2",
    source_id: "source-1",
    starts_at: todayAt(14),
    ends_at: todayAt(15),
    title: "Английский",
    location: "https://zoom.example/j/1",
    place_id: null,
    online: true,
  },
];

describe("schedule", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows busy time and what the last sync changed", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": {
        body: calendar({
          sources: [
            source(),
            source({
              id: "source-2",
              kind: "ics_url",
              name: "ИТМО",
              ics_url: "https://calendar.example/feed.ics",
              last_sync_error: "timeout",
            }),
          ],
        }),
      },
      "GET /api/schedule/busy": { body: BUSY },
    });
    const { user } = renderApp("/app/schedule");

    expect(
      await screen.findByRole("heading", { name: "Моё расписание" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Матанализ")).toBeInTheDocument();
    // Where a class is: an online one shows as such, not as its meeting link.
    expect(screen.getByTitle("Матанализ — ауд. 512")).toBeInTheDocument();
    const online = screen.getByTitle("Английский — Онлайн");
    // Each subject has its own colour; an online class is drawn hollow.
    expect(online).toHaveClass("sm-online");
    expect(screen.getByTitle("Матанализ — ауд. 512")).not.toHaveClass(
      "sm-online",
    );
    expect(online.style.borderColor).not.toBe(
      screen.getByTitle("Матанализ — ауд. 512").style.borderColor,
    );

    // Sources have a tab of their own.
    await user.click(screen.getByRole("tab", { name: /Источники/ }));
    expect(screen.getByText(/добавлено 12/)).toBeInTheDocument();
    expect(screen.getByText("calendar.example")).toBeInTheDocument();
    expect(
      screen.getByText(/Сервер календаря не ответил вовремя/),
    ).toBeInTheDocument();
  });

  it("imports a calendar by link", async () => {
    let sources = [source()];
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": () => ({ body: calendar({ sources }) }),
      "GET /api/schedule/busy": { body: [] },
      "POST /api/schedule/sources/ics": () => {
        const created = source({
          id: "source-2",
          kind: "ics_url",
          name: "ИТМО",
          ics_url: "https://calendar.example/feed.ics",
        });
        sources = [...sources, created];
        return { status: 201, body: created };
      },
    });
    const { user } = renderApp("/app/schedule?tab=sources");

    await user.type(
      await screen.findByLabelText("Ссылка на календарь"),
      "webcal://calendar.example/feed.ics",
    );
    await user.click(screen.getByRole("button", { name: "Импортировать" }));

    expect(await screen.findByText("ИТМО")).toBeInTheDocument();
    expect(
      calls.find((call) => call.path === "/api/schedule/sources/ics")?.body,
    ).toEqual({ url: "webcal://calendar.example/feed.ics" });
    expect(screen.getByLabelText("Ссылка на календарь")).toHaveValue("");
  });

  it("explains why a link was rejected", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/schedule/busy": { body: [] },
      "POST /api/schedule/sources/ics": {
        status: 400,
        body: apiError("ics_blocked_address"),
      },
    });
    const { user } = renderApp("/app/schedule?tab=sources");

    await user.type(
      await screen.findByLabelText("Ссылка на календарь"),
      "http://192.168.0.1/cal.ics",
    );
    await user.click(screen.getByRole("button", { name: "Импортировать" }));

    expect(
      await screen.findByText(/адреса во внутренней сети/),
    ).toBeInTheDocument();
  });

  it("creates a weekly template with odd weeks", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar({ sources: [] }) },
      "GET /api/schedule/busy": { body: [] },
      "POST /api/schedule/sources/template": {
        status: 201,
        body: source(),
      },
    });
    const { router, user } = renderApp("/app/schedule/template/new");

    await user.type(
      await screen.findByLabelText("Начало семестра"),
      "2026-09-01",
    );
    await user.type(screen.getByLabelText("Конец семестра"), "2026-12-30");
    const row = within(screen.getByRole("listitem", { name: "Пара 1" }));
    await user.selectOptions(row.getByLabelText("День"), "2");
    await user.selectOptions(row.getByLabelText("Недели"), "odd");
    await user.type(row.getByLabelText("Предмет"), "Физика");
    await user.selectOptions(row.getByLabelText("Место"), "place-1");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await screen.findByRole("heading", { name: "Моё расписание" });
    expect(router.state.location.pathname).toBe("/app/schedule");
    expect(
      calls.find((call) => call.path === "/api/schedule/sources/template")
        ?.body,
    ).toEqual({
      name: "Пары",
      timezone: "Europe/Moscow",
      term_start: "2026-09-01",
      term_end: "2026-12-30",
      parity_anchor: null,
      entries: [
        {
          id: null,
          weekday: 2,
          starts_at: "09:00",
          ends_at: "10:30",
          weeks: "odd",
          title: "Физика",
          place_id: "place-1",
          online: false,
        },
      ],
      breaks: [],
    });
  });

  it("a class held online has no place", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "PUT /api/schedule/sources/source-1/template": { body: source() },
    });
    const { user } = renderApp("/app/schedule/template/source-1");

    const row = within(await screen.findByRole("listitem", { name: "Пара 1" }));
    await user.selectOptions(row.getByLabelText("Место"), "Онлайн");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() =>
      expect(calls.some((call) => call.method === "PUT")).toBe(true),
    );
    const body = calls.find((call) => call.method === "PUT")?.body as {
      entries: { place_id: string | null; online: boolean }[];
    };
    expect(body.entries[0]).toMatchObject({ place_id: null, online: true });
  });

  it("does not send a template with a class that ends before it starts", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
    });
    const { user } = renderApp("/app/schedule/template/source-1");

    const row = within(await screen.findByRole("listitem", { name: "Пара 1" }));
    await user.clear(row.getByLabelText("Конец"));
    await user.type(row.getByLabelText("Конец"), "08:00");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    expect(
      await screen.findByText("Пара должна закончиться позже, чем началась."),
    ).toBeInTheDocument();
    expect(calls.some((call) => call.method === "PUT")).toBe(false);
  });

  it("a tutor sees a student's schedule but cannot change it", async () => {
    const student = {
      id: "student-1",
      full_name: "Иван Ученик",
      birth_date: null,
      has_account: true,
      guardian_consent_required: true,
      tutorings: [],
      guardians: [],
      allowed_actions: ["student.view", "student.schedule"],
    } satisfies StudentDetail;
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/students/student-1": { body: student },
      "GET /api/schedule": {
        body: calendar({
          user_id: "user-2",
          allowed_actions: ["calendar.view"],
        }),
      },
      "GET /api/schedule/busy": { body: BUSY },
    });
    const { user } = renderApp("/app/students/student-1");

    await user.click(
      await screen.findByRole("link", { name: "Расписание ученика" }),
    );

    expect(
      await screen.findByRole("heading", {
        name: "Расписание: Иван Ученик",
      }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Матанализ")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Удалить" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Импорт календаря" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /Добавить шаблон/ }),
    ).not.toBeInTheDocument();
  });

  it("closes time by hand and removes it again", async () => {
    const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000);
    tomorrow.setHours(15, 0, 0, 0);
    const dentist = {
      id: "block-1",
      source_id: "manual-1",
      starts_at: tomorrow.toISOString(),
      ends_at: new Date(tomorrow.getTime() + 60 * 60 * 1000).toISOString(),
      title: "Стоматолог",
      location: null,
      place_id: null,
      online: false,
    };
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": {
        body: calendar({
          sources: [
            source(),
            source({ id: "manual-1", kind: "manual", name: "Разовые дела" }),
          ],
        }),
      },
      "GET /api/schedule/busy": { body: [...BUSY, dentist] },
      "POST /api/schedule/blocks": (body) => ({
        status: 201,
        body: { ...dentist, id: "block-2", ...(body as object) },
      }),
      "DELETE /api/schedule/blocks/block-1": { status: 204 },
    });
    const { user } = renderApp("/app/schedule");

    const list = await screen.findByRole("list", {
      name: "Разовые дела впереди",
    });
    expect(within(list).getByText("Стоматолог")).toBeInTheDocument();
    // The hand-made source is not one of the imports.
    expect(screen.getByRole("tab", { name: /Источники/ })).toHaveTextContent(
      /^Источники1$/,
    );

    await user.type(screen.getByLabelText("Что за дело"), "Поездка");
    await user.click(screen.getByRole("button", { name: "Закрыть это время" }));
    await waitFor(() =>
      expect(calls.some((call) => call.path === "/api/schedule/blocks")).toBe(
        true,
      ),
    );
    const sent = calls.find((call) => call.path === "/api/schedule/blocks")
      ?.body as { title: string; starts_at: string; ends_at: string };
    expect(sent.title).toBe("Поездка");
    expect(Date.parse(sent.ends_at) - Date.parse(sent.starts_at)).toBe(
      2 * 60 * 60 * 1000,
    );

    await user.click(
      within(list).getByRole("button", { name: "Убрать «Стоматолог»" }),
    );
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === "DELETE" &&
            call.path === "/api/schedule/blocks/block-1",
        ),
      ).toBe(true),
    );
  });

  it("a tutor sees the students' busy time in their own schedule", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/schedule": { body: calendar() },
      "GET /api/schedule/busy": { body: BUSY },
      "GET /api/tutor/students": {
        body: [
          {
            id: "tutoring-1",
            subject: "Математика",
            price_kopecks: 150000,
            duration_minutes: 60,
            format: "online",
            created_at: "2026-12-01T00:00:00Z",
            student: { id: "student-1", full_name: "Иван", has_account: true },
          },
        ],
      },
    });
    const { user } = renderApp("/app/schedule");

    const toggle = await screen.findByRole("button", { name: "Иван" });
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect((await screen.findAllByText(/^Иван: /)).length).toBeGreaterThan(0);

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await waitFor(() =>
      expect(screen.queryAllByText(/^Иван: /)).toHaveLength(0),
    );
  });
});
