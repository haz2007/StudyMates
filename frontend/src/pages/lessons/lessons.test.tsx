import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, onTestFinished, vi } from "vitest";

import type { LessonOut } from "@/api/types";
import { makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

function tomorrowAt(hour: number, minute = 0): Date {
  const day = new Date();
  day.setDate(day.getDate() + 1);
  day.setHours(hour, minute, 0, 0);
  return day;
}

function lesson(overrides: Partial<LessonOut> = {}): LessonOut {
  return {
    id: "lesson-1",
    tutoring_id: "tutoring-1",
    series_id: null,
    tutor_id: "user-1",
    tutor_name: "Анна Петрова",
    student_id: "student-1",
    student_name: "Иван",
    subject: "Математика",
    starts_at: tomorrowAt(10).toISOString(),
    ends_at: tomorrowAt(11).toISOString(),
    format: "online",
    status: "requested",
    price_kopecks: 150000,
    late_cancellation: false,
    cancel_reason: null,
    conflict: false,
    allowed_actions: ["lesson.book", "lesson.confirm"],
    ...overrides,
  };
}

describe("lessons", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens a lesson panel and closes it without changing the schedule tab", async () => {
    const original = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      "showModal",
    );
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
      configurable: true,
      value(this: HTMLDialogElement) {
        this.open = true;
      },
    });
    onTestFinished(() => {
      if (original)
        Object.defineProperty(
          HTMLDialogElement.prototype,
          "showModal",
          original,
        );
      else Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    });
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/lessons/lesson-1": {
        body: {
          lesson: lesson({
            status: "confirmed",
            allowed_actions: ["lesson.book"],
          }),
          meeting_url: "https://meet.example/room",
          can_edit_meeting: true,
          can_view_homework: false,
        },
      },
    });
    const { user, router } = renderApp(
      "/app/schedule?tab=sources&lesson=lesson-1",
    );
    const drawer = await screen.findByRole("dialog", { name: "Занятие" });
    const meeting = await within(drawer).findByRole("link", {
      name: "Подключиться",
    });
    expect(meeting).toHaveAttribute("href", "https://meet.example/room");
    await user.click(
      within(drawer).getByRole("button", { name: "Закрыть карточку" }),
    );
    expect(router.state.location.search).toBe("?tab=sources");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("reveals payments in place without leaving the selected tab", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/lessons": { body: [] },
      "GET /api/payments": { body: [] },
    });
    const { user, router } = renderApp("/app/lessons?tab=history");
    await user.click(await screen.findByText("Оплаты", { exact: true }));
    expect(
      await screen.findByRole("heading", {
        name: "Неоплаченных начислений нет",
      }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/app/lessons");
    expect(screen.getByRole("tab", { name: "История" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("a student picks a free time and waits for the tutor", async () => {
    const { calls } = mockApi({
      "GET /api/me": {
        body: makeMe({
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2006-04-01" },
        }),
      },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Иван",
          birth_date: "2006-04-01",
          has_account: true,
          guardian_consent_required: true,
          tutorings: [
            {
              id: "tutoring-1",
              tutor_id: "tutor-1",
              tutor_name: "Анна Репетитор",
              subject: "Математика",
              price_kopecks: 150000,
              duration_minutes: 60,
              format: "online",
              created_at: "2026-12-01T00:00:00Z",
            },
          ],
          guardians: [],
          allowed_actions: ["student.view", "student.edit", "student.schedule"],
        },
      },
      "GET /api/lessons/slots/tutoring-1": {
        body: {
          timezone: "Europe/Moscow",
          duration_minutes: 60,
          format: "online",
          free: [
            {
              start: tomorrowAt(10).toISOString(),
              end: tomorrowAt(12).toISOString(),
            },
          ],
          slots: [],
          zones: [],
          truncated: false,
          explanation: null,
        },
      },
      "POST /api/lessons": (body) => ({
        status: 201,
        body: lesson({
          tutor_id: "tutor-1",
          starts_at: (body as { starts_at: string }).starts_at,
          ends_at: tomorrowAt(11, 30).toISOString(),
          allowed_actions: ["lesson.book"],
        }),
      }),
    });
    const { user } = renderApp(
      "/app/lessons/book/tutoring-1?student=student-1",
    );

    expect(
      await screen.findByText("Математика · Анна Репетитор"),
    ).toBeInTheDocument();
    const times = within(
      screen
        .getByRole("heading", { name: /Когда свободны оба/ })
        .closest("section")!,
    );
    expect(
      times
        .getAllByRole("button", { pressed: false })
        .map((b) => b.textContent),
    ).toEqual(["10:00", "10:30", "11:00"]);

    await user.click(times.getByRole("button", { name: "10:30" }));
    await user.click(screen.getByRole("button", { name: "Записаться" }));

    expect(
      await screen.findByText(/Заявка отправлена репетитору/),
    ).toBeInTheDocument();
    const sent = calls.find((call) => call.path === "/api/lessons")?.body;
    expect(sent).toEqual({
      tutoring_id: "tutoring-1",
      starts_at: tomorrowAt(10, 30).toISOString(),
    });
  });

  it("a tutor confirms one request and declines another", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/lessons": {
        body: [
          lesson(),
          lesson({
            id: "lesson-2",
            student_name: "Мария",
            starts_at: tomorrowAt(15).toISOString(),
            ends_at: tomorrowAt(16).toISOString(),
          }),
        ],
      },
      "POST /api/lessons/lesson-1/confirm": {
        body: lesson({ status: "confirmed", allowed_actions: ["lesson.book"] }),
      },
      "POST /api/lessons/lesson-2/cancel": {
        body: lesson({
          id: "lesson-2",
          status: "cancelled",
          allowed_actions: [],
        }),
      },
    });
    const { user } = renderApp("/app/tutor?tab=lessons");

    expect(
      await screen.findByText("2 заявки ждут вашего подтверждения."),
    ).toBeInTheDocument();
    const [ivan, maria] = within(
      screen.getByRole("list", { name: "Занятия" }),
    ).getAllByRole("listitem");

    await user.click(
      within(ivan!).getByRole("button", { name: "Подтвердить" }),
    );
    await user.click(within(maria!).getByRole("button", { name: "Отклонить" }));
    await user.type(within(maria!).getByLabelText("Причина"), "Занята");
    await user.click(
      within(maria!).getByRole("button", { name: "Да, отклонить" }),
    );

    await waitFor(() =>
      expect(
        calls.find((call) => call.path === "/api/lessons/lesson-2/cancel")
          ?.body,
      ).toEqual({ reason: "Занята" }),
    );
    expect(
      calls.some((call) => call.path === "/api/lessons/lesson-1/confirm"),
    ).toBe(true);
  });

  it("a student books every week and sees the weeks left out", async () => {
    const { calls } = mockApi({
      "GET /api/me": {
        body: makeMe({
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2006-04-01" },
        }),
      },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Иван",
          birth_date: "2006-04-01",
          has_account: true,
          guardian_consent_required: true,
          tutorings: [
            {
              id: "tutoring-1",
              tutor_id: "tutor-1",
              tutor_name: "Анна Репетитор",
              subject: "Математика",
              price_kopecks: 150000,
              duration_minutes: 60,
              format: "online",
              created_at: "2026-12-01T00:00:00Z",
            },
          ],
          guardians: [],
          allowed_actions: ["student.view", "student.edit", "student.schedule"],
        },
      },
      "GET /api/lessons/slots/tutoring-1": {
        body: {
          timezone: "Europe/Moscow",
          duration_minutes: 60,
          format: "online",
          free: [
            {
              start: tomorrowAt(10).toISOString(),
              end: tomorrowAt(11).toISOString(),
            },
          ],
          slots: [],
          zones: [],
          truncated: false,
          explanation: null,
        },
      },
      "POST /api/lessons/series": {
        status: 201,
        body: {
          series_id: "series-1",
          booked: [1, 2, 3].map((week) =>
            lesson({ id: `lesson-${week}`, series_id: "series-1" }),
          ),
          skipped: [
            {
              starts_at: tomorrowAt(10).toISOString(),
              code: "slot_unavailable",
            },
          ],
        },
      },
    });
    const { user } = renderApp(
      "/app/lessons/book/tutoring-1?student=student-1",
    );

    await user.click(await screen.findByRole("button", { name: "10:00" }));
    await user.click(screen.getByLabelText("Каждую неделю"));
    await user.selectOptions(screen.getByLabelText("Сколько недель"), "4");
    await user.click(screen.getByRole("button", { name: "Записаться" }));

    expect(
      await screen.findByText(/Отправлено на подтверждение занятий: 3/),
    ).toHaveTextContent("Пропущены недели, где время занято");
    expect(
      calls.find((call) => call.path === "/api/lessons/series")?.body,
    ).toEqual({
      tutoring_id: "tutoring-1",
      starts_at: tomorrowAt(10).toISOString(),
      weeks: 4,
    });
  });

  it("a lesson that busy time now overlaps asks to be moved", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/lessons": {
        body: [
          lesson({
            status: "confirmed",
            conflict: true,
            allowed_actions: ["lesson.book"],
          }),
        ],
      },
    });
    renderApp("/app/tutor?tab=lessons");

    expect(
      await screen.findByText("пересекается с расписанием"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Перенести" })).toHaveAttribute(
      "href",
      "/app/lessons/book/tutoring-1?student=student-1&reschedule=lesson-1",
    );
  });
});
